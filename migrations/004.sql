-- Research versions never share an active pointer with Support memory.
CREATE TABLE improvers (
    id text PRIMARY KEY,
    scope text NOT NULL REFERENCES scopes ON DELETE CASCADE,
    parent text,
    strategy jsonb NOT NULL,
    hash text NOT NULL,
    experiment text UNIQUE,
    created timestamptz NOT NULL DEFAULT now(),
    UNIQUE(scope,id),
    FOREIGN KEY(scope,parent) REFERENCES improvers(scope,id)
);
CREATE TABLE meta_studies (
    scope text PRIMARY KEY REFERENCES scopes ON DELETE CASCADE,
    seed text NOT NULL,
    active text NOT NULL,
    support text NOT NULL,
    protocol text NOT NULL,
    revision integer NOT NULL DEFAULT 0,
    FOREIGN KEY(scope,seed) REFERENCES improvers(scope,id),
    FOREIGN KEY(scope,active) REFERENCES improvers(scope,id),
    FOREIGN KEY(scope,support) REFERENCES versions(scope,id)
);
CREATE TABLE meta_rounds (
    experiment text PRIMARY KEY REFERENCES experiments ON DELETE CASCADE,
    scope text NOT NULL REFERENCES meta_studies ON DELETE CASCADE,
    iteration integer NOT NULL,
    incumbent text NOT NULL,
    challenger text,
    revision integer NOT NULL,
    UNIQUE(scope,iteration),
    FOREIGN KEY(scope,incumbent) REFERENCES improvers(scope,id),
    FOREIGN KEY(scope,challenger) REFERENCES improvers(scope,id)
);
CREATE TABLE meta_steps (
    experiment text REFERENCES meta_rounds ON DELETE CASCADE,
    step text,
    result jsonb NOT NULL,
    PRIMARY KEY(experiment,step)
);
CREATE TABLE meta_panels (
    id text PRIMARY KEY,
    selection text UNIQUE NOT NULL REFERENCES panels,
    holdout text UNIQUE NOT NULL REFERENCES panels,
    experiment text UNIQUE,
    created timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK(selection<>holdout)
);
ALTER TABLE calls ADD COLUMN research_stage text
    CHECK(research_stage IN ('shared','fixed','adaptive','mutation','challenger'));
