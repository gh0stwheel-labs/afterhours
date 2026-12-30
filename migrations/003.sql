ALTER TABLE calls ADD COLUMN reserved_tokens bigint;
ALTER TABLE calls ADD COLUMN reserved_usd numeric;
ALTER TABLE calls ADD COLUMN session_id text;
CREATE INDEX trial_sessions ON trials(session_id);
CREATE INDEX session_traces ON traces(session_id,created);
