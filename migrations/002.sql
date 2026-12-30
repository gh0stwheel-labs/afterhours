CREATE TABLE confirmations(
 scope text PRIMARY KEY REFERENCES scopes ON DELETE CASCADE,
 created timestamptz DEFAULT now(), configuration text NOT NULL);
CREATE TABLE showcases(
 kind text PRIMARY KEY, screens jsonb NOT NULL, created timestamptz DEFAULT now());
