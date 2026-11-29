CREATE TABLE IF NOT EXISTS measurement_allocations(id TEXT PRIMARY KEY,at TEXT NOT NULL,measurement_id TEXT NOT NULL REFERENCES measurements(id),movement_id TEXT NOT NULL REFERENCES movements(id),qty TEXT NOT NULL,value TEXT NOT NULL,reason TEXT NOT NULL,reversal_of TEXT UNIQUE REFERENCES measurement_allocations(id));
CREATE INDEX IF NOT EXISTS allocation_pool ON measurement_allocations(movement_id);
CREATE INDEX IF NOT EXISTS allocation_measurement ON measurement_allocations(measurement_id);
