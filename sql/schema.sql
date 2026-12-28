-- Shared by the local DuckDB warehouse and Azure SQL Database: only types both accept.
CREATE TABLE complaint (
    cmplid          INT          NOT NULL PRIMARY KEY,
    odi_no          INT          NOT NULL,
    make            VARCHAR(100) NOT NULL,
    model           VARCHAR(256) NOT NULL,
    model_year      SMALLINT     NOT NULL,
    component_raw   VARCHAR(256) NOT NULL,
    component_group VARCHAR(40)  NOT NULL,
    date_added      DATE         NOT NULL,
    date_failed     DATE,
    crash           SMALLINT     NOT NULL,
    fire            SMALLINT     NOT NULL,
    injured         INT          NOT NULL,
    deaths          INT          NOT NULL,
    first_seen_file VARCHAR(100) NOT NULL
);

CREATE TABLE recall (
    campaign_no     VARCHAR(12)  NOT NULL,
    make            VARCHAR(100) NOT NULL,
    model           VARCHAR(256) NOT NULL,
    model_year      SMALLINT     NOT NULL,
    component_group VARCHAR(40)  NOT NULL,
    reported_on     DATE         NOT NULL,
    PRIMARY KEY (campaign_no, make, model, model_year, component_group)
);

CREATE TABLE investigation (
    action_no       VARCHAR(10)  NOT NULL,
    make            VARCHAR(100) NOT NULL,
    model           VARCHAR(256) NOT NULL,
    model_year      SMALLINT     NOT NULL,
    component_group VARCHAR(40)  NOT NULL,
    opened_on       DATE         NOT NULL,
    closed_on       DATE,
    PRIMARY KEY (action_no, make, model, model_year, component_group)
);

CREATE TABLE load_run (
    run_id      VARCHAR(40)  NOT NULL PRIMARY KEY,
    file_name   VARCHAR(100) NOT NULL,
    sha256      VARCHAR(64)  NOT NULL,
    rows_in     INT          NOT NULL,
    rows_new    INT          NOT NULL,
    rows_changed INT         NOT NULL,
    started_at  DATETIME     NOT NULL,
    finished_at DATETIME     NOT NULL
);
