"""Two functions. `daily_pull` copies new NHTSA files to blob storage and queues them.
`load_blob` takes one queued file and merges it into Azure SQL, so a slow load never blocks a pull.
"""

import json
import logging
import os
import tempfile
from pathlib import Path

import azure.functions as func
from azure.identity import ManagedIdentityCredential
from azure.storage.blob import BlobServiceClient

from radar import azure_sql
from radar.download import fetch
from radar.layouts import SOURCES

app = func.FunctionApp()
LAYOUTS = {Path(source).name: layout for source, layout in SOURCES.items()}


def container():
    account = os.environ["RAW_ACCOUNT"]
    credential = ManagedIdentityCredential(client_id=os.environ["AZURE_CLIENT_ID"])
    service = BlobServiceClient(f"https://{account}.blob.core.windows.net", credential=credential)
    return service.get_container_client("raw")


@app.timer_trigger(schedule="0 0 12 * * *", arg_name="timer", use_monitor=True)
@app.queue_output(arg_name="queue", queue_name="loads", connection="AzureWebJobsStorage")
def daily_pull(timer: func.TimerRequest, queue: func.Out[list[str]]) -> None:
    raw, messages, failed = container(), [], []
    with tempfile.TemporaryDirectory() as folder:
        for source in SOURCES:
            try:
                path, _ = fetch(source, Path(folder))
            except OSError as error:  # try again tomorrow; the other files still load
                logging.warning("skipped %s: %s", source, error)
                failed.append(source)
                continue
            name = f"{path.parent.name}/{path.name}"
            blob = raw.get_blob_client(name)
            if not blob.exists():
                with path.open("rb") as handle:
                    blob.upload_blob(handle)
            # Always queued: the merge is safe to repeat, and each day's run leaves a load record.
            messages.append(json.dumps({"blob": name}))
            path.unlink()
    queue.set(messages)
    logging.info("queued %d files, skipped %d", len(messages), len(failed))


@app.queue_trigger(arg_name="message", queue_name="loads", connection="AzureWebJobsStorage")
def load_blob(message: func.QueueMessage) -> None:
    name = json.loads(message.get_body())["blob"]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / Path(name).name
        with path.open("wb") as handle:
            container().download_blob(name).readinto(handle)
        connection = azure_sql.connect()
        try:
            azure_sql.create_tables(connection)
            result = azure_sql.load_file(connection, path, LAYOUTS[path.name])
        finally:
            connection.close()
    logging.info("loaded %s", json.dumps(result))
