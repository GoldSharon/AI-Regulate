from . import store


DEPARTMENTS = ('RBI', 'SEBI', 'IRDAI')
COUNTS = ('sources', 'findings', 'new_obligations', 'pending', 'still_open', 'approved', 'rejected', 'high', 'medium', 'low')


def overview():
    with store.connect() as conn:
        rows = conn.execute('''WITH reviews AS (
            SELECT f.case_id, count(*) AS findings,
                count(*) FILTER (WHERE f.status='awaiting_review') AS pending,
                count(*) FILTER (WHERE f.status='approved') AS approved,
                count(*) FILTER (WHERE f.status='rejected') AS rejected,
                count(*) FILTER (WHERE t.status IN ('open','in_progress')) AS still_open,
                count(*) FILTER (WHERE f.payload->>'severity'='high') AS high,
                count(*) FILTER (WHERE f.payload->>'severity'='medium') AS medium,
                count(*) FILTER (WHERE f.payload->>'severity'='low') AS low
            FROM clausework_lab.findings f LEFT JOIN clausework_lab.tasks t ON t.finding_id=f.id GROUP BY f.case_id
        ), scoped AS (
            SELECT c.*, c.created_at >= now()-interval '30 days' AS recent,
                (SELECT coalesce(sum(jsonb_array_length(unit->'duties')),0) FROM jsonb_array_elements(c.inventory) unit) AS duties
            FROM clausework_lab.dashboard_case_scope c
        ) SELECT department, grouping(department) AS overall, count(*) AS sources,
            CASE WHEN count(*) FILTER (WHERE recent AND inventory='[]'::jsonb)>0 THEN NULL
                 ELSE coalesce(sum(duties) FILTER (WHERE recent),0)::bigint END AS new_obligations,
            coalesce(sum(findings),0)::bigint AS findings, coalesce(sum(pending),0)::bigint AS pending,
            coalesce(sum(approved),0)::bigint AS approved, coalesce(sum(rejected),0)::bigint AS rejected,
            coalesce(sum(still_open),0)::bigint AS still_open, coalesce(sum(high),0)::bigint AS high,
            coalesce(sum(medium),0)::bigint AS medium, coalesce(sum(low),0)::bigint AS low
            FROM scoped LEFT JOIN reviews ON case_id=id GROUP BY GROUPING SETS ((),(department))''').fetchall()
    empty = {**dict.fromkeys(COUNTS, 0), 'sensitive_fields': None}
    result = {'departments': {code: empty.copy() for code in DEPARTMENTS}, 'unassigned_findings': 0}
    for row in rows:
        metrics = {**{name: row[name] for name in COUNTS}, 'sensitive_fields': None}
        if row['overall']:
            result['totals'] = metrics
        elif row['department']:
            result['departments'][row['department']] = metrics
        else:
            result['unassigned_findings'] = metrics['findings']
    return result
