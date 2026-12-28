-- T-SQL. Moves staged rows into the tables. Running it twice adds nothing.
-- Each statement returns two counts: rows added and rows changed.
-- table: complaint
SET NOCOUNT ON;
DECLARE @done TABLE (what NVARCHAR(10));
MERGE complaint WITH (HOLDLOCK) AS t
USING complaint_stage AS s ON t.cmplid = s.cmplid
WHEN MATCHED AND EXISTS (
    SELECT s.odi_no, s.make, s.model, s.model_year, s.component_raw, s.component_group,
           s.date_added, s.date_failed, s.crash, s.fire, s.injured, s.deaths
    EXCEPT
    SELECT t.odi_no, t.make, t.model, t.model_year, t.component_raw, t.component_group,
           t.date_added, t.date_failed, t.crash, t.fire, t.injured, t.deaths)
THEN UPDATE SET odi_no = s.odi_no, make = s.make, model = s.model, model_year = s.model_year,
    component_raw = s.component_raw, component_group = s.component_group,
    date_added = s.date_added, date_failed = s.date_failed, crash = s.crash, fire = s.fire,
    injured = s.injured, deaths = s.deaths
WHEN NOT MATCHED THEN INSERT (cmplid, odi_no, make, model, model_year, component_raw,
    component_group, date_added, date_failed, crash, fire, injured, deaths, first_seen_file)
VALUES (s.cmplid, s.odi_no, s.make, s.model, s.model_year, s.component_raw,
    s.component_group, s.date_added, s.date_failed, s.crash, s.fire, s.injured, s.deaths,
    s.first_seen_file)
OUTPUT $action INTO @done;
SELECT COALESCE(SUM(IIF(what = 'INSERT', 1, 0)), 0), COALESCE(SUM(IIF(what = 'UPDATE', 1, 0)), 0)
FROM @done;
-- table: recall
SET NOCOUNT ON;
DECLARE @done TABLE (what NVARCHAR(10));
MERGE recall WITH (HOLDLOCK) AS t
USING recall_stage AS s ON t.campaign_no = s.campaign_no AND t.make = s.make
    AND t.model = s.model AND t.model_year = s.model_year AND t.component_group = s.component_group
WHEN MATCHED AND t.reported_on <> s.reported_on THEN UPDATE SET reported_on = s.reported_on
WHEN NOT MATCHED THEN INSERT (campaign_no, make, model, model_year, component_group, reported_on)
VALUES (s.campaign_no, s.make, s.model, s.model_year, s.component_group, s.reported_on)
OUTPUT $action INTO @done;
SELECT COALESCE(SUM(IIF(what = 'INSERT', 1, 0)), 0), COALESCE(SUM(IIF(what = 'UPDATE', 1, 0)), 0)
FROM @done;
-- table: investigation
SET NOCOUNT ON;
DECLARE @done TABLE (what NVARCHAR(10));
MERGE investigation WITH (HOLDLOCK) AS t
USING investigation_stage AS s ON t.action_no = s.action_no AND t.make = s.make
    AND t.model = s.model AND t.model_year = s.model_year AND t.component_group = s.component_group
WHEN MATCHED AND EXISTS (SELECT s.opened_on, s.closed_on EXCEPT SELECT t.opened_on, t.closed_on)
THEN UPDATE SET opened_on = s.opened_on, closed_on = s.closed_on
WHEN NOT MATCHED THEN INSERT
    (action_no, make, model, model_year, component_group, opened_on, closed_on)
VALUES (s.action_no, s.make, s.model, s.model_year, s.component_group, s.opened_on, s.closed_on)
OUTPUT $action INTO @done;
SELECT COALESCE(SUM(IIF(what = 'INSERT', 1, 0)), 0), COALESCE(SUM(IIF(what = 'UPDATE', 1, 0)), 0)
FROM @done;
