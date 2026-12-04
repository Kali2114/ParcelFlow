-- 1. RIGHT JOIN: facilities with no vehicle based there
SELECT f.name FROM vehicles v RIGHT JOIN facilities f ON f.facility_id = v.base_facility_id WHERE v.vehicle_id IS NULL;

-- 2. ALTER TABLE: add a column, show it, remove it again
ALTER TABLE vehicles ADD COLUMN last_service_date DATE NULL;
DESCRIBE vehicles;
ALTER TABLE vehicles DROP COLUMN last_service_date;

-- 3. INDEX + EXPLAIN: full scan before, index lookup after
EXPLAIN SELECT * FROM shipments WHERE receiver_city = 'Siedlce';
CREATE INDEX idx_shipments_receiver_city ON shipments(receiver_city);
EXPLAIN SELECT * FROM shipments WHERE receiver_city = 'Siedlce';
DROP INDEX idx_shipments_receiver_city ON shipments;
DESCRIBE shipments;

-- 4. GRANT / REVOKE: take DELETE away from the app user, show it, give it back
SHOW GRANTS FOR 'parcelflowapp'@'%';
REVOKE DELETE ON parcelflow.* FROM 'parcelflowapp'@'%';
SHOW GRANTS FOR 'parcelflowapp'@'%';
GRANT DELETE ON parcelflow.* TO 'parcelflowapp'@'%';
SHOW GRANTS FOR 'parcelflowapp'@'%';
