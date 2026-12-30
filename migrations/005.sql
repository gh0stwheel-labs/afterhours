-- The time budget of an experiment runs from its first start, not from enqueueing.
ALTER TABLE experiments ADD COLUMN started timestamptz;
