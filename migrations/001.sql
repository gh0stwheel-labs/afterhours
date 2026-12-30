CREATE TABLE scopes(
 id text PRIMARY KEY, owner text NOT NULL, mode text NOT NULL CHECK(mode IN ('fixture','live')),
 active text NOT NULL, revision int NOT NULL DEFAULT 0, closed boolean NOT NULL DEFAULT false,
 expires timestamptz NOT NULL, created timestamptz NOT NULL DEFAULT now());
CREATE UNIQUE INDEX personal ON scopes(owner,mode) WHERE NOT closed;
CREATE TABLE versions(
 id text PRIMARY KEY, scope text NOT NULL REFERENCES scopes ON DELETE CASCADE, parent text,
 lessons jsonb NOT NULL, hash text NOT NULL, experiment text, created timestamptz NOT NULL DEFAULT now(),
 UNIQUE(scope,id));
ALTER TABLE scopes ADD FOREIGN KEY(id,active) REFERENCES versions(scope,id) DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE lessons(
 id text PRIMARY KEY, scope text NOT NULL REFERENCES scopes ON DELETE CASCADE,
 content text NOT NULL CHECK(length(content) BETWEEN 1 AND 500), evidence jsonb NOT NULL,
 created timestamptz NOT NULL DEFAULT now(), UNIQUE(scope,content));
CREATE TABLE experiments(
 id text PRIMARY KEY, scope text NOT NULL REFERENCES scopes ON DELETE CASCADE,
 baseline text NOT NULL, revision int NOT NULL, candidate text, manifest jsonb NOT NULL,
 status text NOT NULL DEFAULT 'queued', decision text, report jsonb, proposal jsonb,
 created timestamptz NOT NULL DEFAULT now(), finished timestamptz,
 FOREIGN KEY(scope,baseline) REFERENCES versions(scope,id), FOREIGN KEY(scope,candidate) REFERENCES versions(scope,id));
CREATE UNIQUE INDEX one_running ON experiments(scope) WHERE decision IS NULL;
CREATE TABLE sessions(
 id text PRIMARY KEY, scope text NOT NULL REFERENCES scopes ON DELETE CASCADE, version text NOT NULL,
 knowledge text NOT NULL, origin text NOT NULL, experiment text REFERENCES experiments ON DELETE CASCADE,
 status text NOT NULL DEFAULT 'active', created timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(scope,version) REFERENCES versions(scope,id));
CREATE UNIQUE INDEX active_chat ON sessions(scope) WHERE origin='chat' AND status='active';
CREATE TABLE traces(
 id text PRIMARY KEY, session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
 checkpoint text NOT NULL, source_checkpoint text, events jsonb NOT NULL, environment jsonb NOT NULL,
 facts jsonb NOT NULL, elapsed_ns bigint NOT NULL, created timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE trials(
 experiment text REFERENCES experiments ON DELETE CASCADE, case_id text, arm text,
 repeat int NOT NULL DEFAULT 0, stage text NOT NULL, group_id text NOT NULL, session_id text,
 outcome jsonb, analysis jsonb, PRIMARY KEY(experiment,case_id,arm,repeat));
CREATE TABLE pairs(
 experiment text REFERENCES experiments ON DELETE CASCADE, case_id text, stage text, group_id text,
 checks jsonb NOT NULL, PRIMARY KEY(experiment,case_id), UNIQUE(experiment,stage,group_id));
CREATE TABLE audit(
 scope text REFERENCES scopes ON DELETE CASCADE, kind text, detail jsonb, created timestamptz DEFAULT now());
CREATE TABLE processed(update_id bigint PRIMARY KEY, owner text, created timestamptz DEFAULT now());
CREATE TABLE panels(id text PRIMARY KEY, cases jsonb NOT NULL, experiment text UNIQUE, created timestamptz DEFAULT now());
CREATE TABLE spent_groups(hash text PRIMARY KEY, panel text NOT NULL);
CREATE TABLE calls(
 id text PRIMARY KEY, run text NOT NULL, trace text, role text NOT NULL, model text NOT NULL,
 live boolean NOT NULL, tokens bigint NOT NULL, usd numeric NOT NULL, measured boolean DEFAULT false,
 usage jsonb, elapsed_ns bigint, created timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE INDEX calls_run ON calls(run);
CREATE INDEX calls_created ON calls(created);
CREATE TABLE capabilities(hash text PRIMARY KEY, checked timestamptz DEFAULT now());
