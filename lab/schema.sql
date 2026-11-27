CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS clausework_lab;

CREATE TABLE IF NOT EXISTS clausework_lab.feed_state (
    source text PRIMARY KEY, checked_at timestamptz, last_success timestamptz, error text
);
CREATE TABLE IF NOT EXISTS clausework_lab.publications (
    source text REFERENCES clausework_lab.feed_state(source), identity text NOT NULL, title text NOT NULL,
    url text NOT NULL, baseline boolean NOT NULL, first_seen timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (source, identity)
);

CREATE TABLE IF NOT EXISTS clausework_lab.cases (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document text NOT NULL CHECK (document IN ('DEMO-VA-01', 'DEMO-VA-02', 'DEMO-VA-03')),
    fingerprint text NOT NULL CHECK (btrim(fingerprint) <> ''),
    status text NOT NULL DEFAULT 'queued' CHECK (status IN
        ('queued', 'processing', 'awaiting_review', 'needs_evidence', 'failed', 'reviewed')),
    lease_token uuid,
    lease_until timestamptz,
    steps jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(steps) = 'array'),
    note text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (document, fingerprint),
    CHECK ((status = 'processing') = (lease_token IS NOT NULL)),
    CHECK ((status = 'processing') = (lease_until IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS lab_work_queue ON clausework_lab.cases (created_at, id)
    WHERE status IN ('queued', 'processing');

ALTER TABLE clausework_lab.cases DROP CONSTRAINT IF EXISTS cases_document_check;
ALTER TABLE clausework_lab.cases ADD CONSTRAINT cases_document_check CHECK (document IN
    ('DEMO-VA-01','DEMO-VA-02','DEMO-VA-03','RBI-DEMO-1','RBI-DEMO-2','RBI-DEMO-3') OR document ~ '^PDF-[a-f0-9]{64}$');
ALTER TABLE clausework_lab.cases ADD COLUMN IF NOT EXISTS inventory jsonb NOT NULL DEFAULT '[]';

CREATE TABLE IF NOT EXISTS clausework_lab.case_departments (
    case_id uuid PRIMARY KEY REFERENCES clausework_lab.cases(id) ON DELETE CASCADE,
    department text NOT NULL CHECK (department IN ('RBI','SEBI','IRDAI'))
);
CREATE TABLE IF NOT EXISTS clausework_lab.upload_mail (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), case_id uuid NOT NULL REFERENCES clausework_lab.cases(id) ON DELETE CASCADE,
    department text NOT NULL CHECK (department IN ('RBI','SEBI','IRDAI')), recipient text NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sending','accepted','failed','uncertain')),
    attempts integer NOT NULL DEFAULT 0, updated_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE clausework_lab.upload_mail ADD COLUMN IF NOT EXISTS purpose text NOT NULL DEFAULT 'upload' CHECK (purpose IN ('upload','review'));
CREATE UNIQUE INDEX IF NOT EXISTS upload_mail_case_purpose ON clausework_lab.upload_mail(case_id,purpose);
ALTER TABLE clausework_lab.upload_mail DROP CONSTRAINT IF EXISTS upload_mail_case_id_key;
ALTER TABLE clausework_lab.upload_mail DROP CONSTRAINT IF EXISTS upload_mail_status_check;
ALTER TABLE clausework_lab.upload_mail ADD CONSTRAINT upload_mail_status_check CHECK (status IN ('queued','sending','accepted','failed','uncertain','cancelled'));
CREATE INDEX IF NOT EXISTS upload_mail_pending ON clausework_lab.upload_mail(updated_at) WHERE status IN ('queued','failed','sending');
CREATE OR REPLACE VIEW clausework_lab.dashboard_case_scope AS
SELECT work.id, work.created_at, work.inventory,
       coalesce(assignment.department, catalogue.department) AS department
FROM clausework_lab.cases work
LEFT JOIN clausework_lab.case_departments assignment ON assignment.case_id=work.id
LEFT JOIN (VALUES ('RBI-DEMO-1','RBI'),('RBI-DEMO-2','RBI'),('RBI-DEMO-3','RBI'))
    AS catalogue(document,department) ON catalogue.document=work.document;

CREATE TABLE IF NOT EXISTS clausework_lab.findings (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES clausework_lab.cases,
    ordinal integer NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    baseline_verified boolean NOT NULL,
    requires_attestation boolean NOT NULL DEFAULT false,
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    status text NOT NULL DEFAULT 'awaiting_review' CHECK (status IN ('awaiting_review', 'approved', 'rejected')),
    UNIQUE (case_id, ordinal)
);

CREATE TABLE IF NOT EXISTS clausework_lab.review_replies (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), code uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    request_id uuid NOT NULL REFERENCES clausework_lab.upload_mail ON DELETE CASCADE,
    finding_id uuid NOT NULL REFERENCES clausework_lab.findings ON DELETE CASCADE, revision integer NOT NULL,
    actor text NOT NULL, decision text NOT NULL CHECK (decision IN ('approve','reject')), note text NOT NULL,
    state text NOT NULL CHECK (state IN ('queued','waiting','applied','blocked','expired')),
    expires_at timestamptz NOT NULL DEFAULT now()+interval '10 minutes', checked_at timestamptz,
    detail text, captured_id text
);
CREATE INDEX IF NOT EXISTS review_replies_waiting ON clausework_lab.review_replies(checked_at) WHERE state IN ('queued','waiting');

CREATE TABLE IF NOT EXISTS clausework_lab.history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    finding_id uuid NOT NULL REFERENCES clausework_lab.findings,
    revision integer NOT NULL CHECK (revision > 1),
    actor text NOT NULL CHECK (btrim(actor) <> ''),
    decision text NOT NULL CHECK (decision IN ('approve', 'edit', 'reject')),
    note text NOT NULL CHECK (btrim(note) <> ''),
    before jsonb NOT NULL,
    after jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (finding_id, revision)
);

CREATE TABLE IF NOT EXISTS clausework_lab.tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    finding_id uuid NOT NULL UNIQUE REFERENCES clausework_lab.findings,
    owner text NOT NULL CHECK (btrim(owner) <> ''),
    action text NOT NULL CHECK (btrim(action) <> ''),
    status text NOT NULL DEFAULT 'open' CHECK (status = 'open'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

ALTER TABLE clausework_lab.tasks DROP CONSTRAINT IF EXISTS tasks_status_check;
ALTER TABLE clausework_lab.tasks ADD CONSTRAINT tasks_status_check CHECK (status IN ('open','in_progress','resolved'));
ALTER TABLE clausework_lab.tasks ADD COLUMN IF NOT EXISTS escalate boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS clausework_lab.alert_routing (
    singleton boolean PRIMARY KEY CHECK (singleton), recipients text[] NOT NULL DEFAULT '{}', revision integer NOT NULL DEFAULT 0
);
INSERT INTO clausework_lab.alert_routing(singleton) VALUES (true) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS clausework_lab.ticket_mail (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), ticket_id uuid NOT NULL REFERENCES clausework_lab.tasks,
    recipient text NOT NULL, status text NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','sending','accepted','failed','uncertain')),
    updated_at timestamptz NOT NULL DEFAULT now(), UNIQUE(ticket_id,recipient)
);
CREATE INDEX IF NOT EXISTS ticket_mail_pending ON clausework_lab.ticket_mail(updated_at) WHERE status IN ('queued','sending');

ALTER TABLE clausework_lab.cases ADD COLUMN IF NOT EXISTS work_drafts jsonb NOT NULL DEFAULT '[]';

CREATE TABLE IF NOT EXISTS clausework_lab.versions (
    kind text NOT NULL, stream text NOT NULL, version bigint NOT NULL CHECK (version > 0),
    event text NOT NULL, actor text NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    snapshot jsonb NOT NULL, PRIMARY KEY (kind, stream, version)
);

CREATE OR REPLACE FUNCTION clausework_lab.no_version_rewrites() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Retained versions are read-only';
END $$;
CREATE OR REPLACE TRIGGER versions_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON clausework_lab.versions
    FOR EACH STATEMENT EXECUTE FUNCTION clausework_lab.no_version_rewrites();

CREATE TABLE IF NOT EXISTS clausework_lab.policy_sources (
    document text NOT NULL, digest text NOT NULL, body bytea NOT NULL,
    PRIMARY KEY(document,digest), CHECK (digest=encode(sha256(body),'hex'))
);
CREATE OR REPLACE TRIGGER sources_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON clausework_lab.policy_sources
    FOR EACH STATEMENT EXECUTE FUNCTION clausework_lab.no_version_rewrites();

CREATE TABLE IF NOT EXISTS clausework_lab.uploads (
    document text PRIMARY KEY, title text NOT NULL, body bytea NOT NULL, manifest jsonb NOT NULL, passages jsonb NOT NULL,
    fingerprint text NOT NULL, CHECK (document='PDF-' || encode(sha256(body),'hex'))
);
CREATE OR REPLACE TRIGGER uploads_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON clausework_lab.uploads
    FOR EACH STATEMENT EXECUTE FUNCTION clausework_lab.no_version_rewrites();
CREATE TABLE IF NOT EXISTS clausework_lab.websites (
    source text PRIMARY KEY, url text NOT NULL UNIQUE, name text NOT NULL, automatic boolean NOT NULL,
    interval_minutes integer CHECK(interval_minutes BETWEEN 5 AND 10080), created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO clausework_lab.websites(source,url,name,automatic) VALUES
    ('RBI','https://www.rbi.org.in/notifications_rss.xml','RBI notifications',true),
    ('SEBI','https://www.sebi.gov.in/sebirss.xml','SEBI circulars',true) ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION clausework_lab.save_version(subject text, key text, label text, who text, data jsonb)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE next_version bigint;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended(subject || ':' || key, 41));
    SELECT coalesce(max(version), 0) + 1 INTO next_version FROM clausework_lab.versions WHERE kind=subject AND stream=key;
    INSERT INTO clausework_lab.versions(kind,stream,version,event,actor,snapshot) VALUES(subject,key,next_version,label,who,data);
    RETURN next_version;
END $$;

CREATE OR REPLACE FUNCTION clausework_lab.capture_case(key uuid, baseline boolean DEFAULT false)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE data jsonb; prior jsonb; latest jsonb; label text; who text;
BEGIN
    SELECT jsonb_build_object('id',work.id,'document',work.document,'fingerprint',work.fingerprint,'status',work.status,
        'created_at',work.created_at,'updated_at',work.updated_at,'note',work.note,'steps',work.steps,
        'inventory',work.inventory,'work_drafts',work.work_drafts,
        'findings', coalesce((SELECT jsonb_agg(f.payload || (to_jsonb(f)-'payload') ORDER BY f.ordinal)
            FROM clausework_lab.findings f WHERE f.case_id=key),'[]'),
        'history', coalesce((SELECT jsonb_agg(to_jsonb(h) ORDER BY h.id) FROM clausework_lab.history h
            JOIN clausework_lab.findings f ON f.id=h.finding_id WHERE f.case_id=key),'[]'),
        'tasks', coalesce((SELECT jsonb_agg(to_jsonb(t) ORDER BY t.created_at,t.id) FROM clausework_lab.tasks t
            JOIN clausework_lab.findings f ON f.id=t.finding_id WHERE f.case_id=key),'[]'))
        INTO data FROM clausework_lab.cases work WHERE work.id=key;
    IF data IS NULL THEN RETURN; END IF;
    SELECT snapshot INTO prior FROM clausework_lab.versions WHERE kind='case' AND stream=key::text ORDER BY version DESC LIMIT 1;
    IF data - 'updated_at' IS NOT DISTINCT FROM prior - 'updated_at' THEN RETURN; END IF;
    who := 'worker';
    IF baseline THEN label := 'migration_baseline'; who := 'migration';
    ELSIF prior IS NULL THEN label := 'case_queued'; who := 'intake';
    ELSIF jsonb_array_length(data->'history') > jsonb_array_length(prior->'history') THEN
        latest := data->'history'->-1; label := 'officer_' || (latest->>'decision'); who := latest->>'actor';
    ELSIF prior->>'status' IS DISTINCT FROM data->>'status' THEN label := data->>'status';
    ELSIF prior->'inventory' = '[]' AND data->'inventory' <> '[]' THEN label := 'inventory_recorded';
    ELSE label := 'case_updated'; END IF;
    PERFORM clausework_lab.save_version('case',key::text,label,who,data);
END $$;

CREATE OR REPLACE FUNCTION clausework_lab.case_version_trigger() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE key uuid;
BEGIN
    IF TG_TABLE_NAME='cases' THEN key := NEW.id;
    ELSIF TG_TABLE_NAME='findings' THEN key := NEW.case_id;
    ELSE SELECT case_id INTO key FROM clausework_lab.findings WHERE id=NEW.finding_id; END IF;
    PERFORM clausework_lab.capture_case(key);
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS case_insert_version ON clausework_lab.cases;
CREATE CONSTRAINT TRIGGER case_insert_version AFTER INSERT ON clausework_lab.cases
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION clausework_lab.case_version_trigger();
DROP TRIGGER IF EXISTS case_update_version ON clausework_lab.cases;
CREATE CONSTRAINT TRIGGER case_update_version AFTER UPDATE ON clausework_lab.cases
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN ((to_jsonb(NEW) - ARRAY['updated_at','lease_token','lease_until'])
        IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['updated_at','lease_token','lease_until'])) EXECUTE FUNCTION clausework_lab.case_version_trigger();
DROP TRIGGER IF EXISTS finding_version ON clausework_lab.findings;
CREATE CONSTRAINT TRIGGER finding_version AFTER INSERT OR UPDATE ON clausework_lab.findings
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION clausework_lab.case_version_trigger();
DROP TRIGGER IF EXISTS review_version ON clausework_lab.history;
CREATE CONSTRAINT TRIGGER review_version AFTER INSERT ON clausework_lab.history
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION clausework_lab.case_version_trigger();
DROP TRIGGER IF EXISTS task_version ON clausework_lab.tasks;
CREATE CONSTRAINT TRIGGER task_version AFTER INSERT OR UPDATE ON clausework_lab.tasks
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION clausework_lab.case_version_trigger();

SELECT clausework_lab.capture_case(id,true) FROM clausework_lab.cases work WHERE NOT EXISTS
    (SELECT 1 FROM clausework_lab.versions WHERE kind='case' AND stream=work.id::text);

CREATE OR REPLACE FUNCTION clausework_lab.capture_feed(key text, label text, observed jsonb DEFAULT NULL)
RETURNS void LANGUAGE sql AS $$
    SELECT clausework_lab.save_version('feed',key,label,CASE WHEN label='migration_baseline' THEN 'migration' ELSE 'monitor' END,
        to_jsonb(feed) || jsonb_build_object('observed_ids',observed,'items',coalesce((SELECT jsonb_agg(to_jsonb(p) ORDER BY p.identity)
            FROM clausework_lab.publications p WHERE p.source=key),'[]'))) FROM clausework_lab.feed_state feed WHERE feed.source=key;
$$;
SELECT clausework_lab.capture_feed(source,'migration_baseline') FROM clausework_lab.feed_state feed WHERE NOT EXISTS
    (SELECT 1 FROM clausework_lab.versions WHERE kind='feed' AND stream=feed.source);
