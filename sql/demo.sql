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

-- 4. GRANT / REVOKE on a separate test account (the app account is not touched)
DROP USER IF EXISTS 'parcelflow_test'@'%';
CREATE USER 'parcelflow_test'@'%' IDENTIFIED BY 'test123';
GRANT SELECT, DELETE ON parcelflow.* TO 'parcelflow_test'@'%';
SHOW GRANTS FOR 'parcelflow_test'@'%';
REVOKE DELETE ON parcelflow.* FROM 'parcelflow_test'@'%';
SHOW GRANTS FOR 'parcelflow_test'@'%';
DROP USER 'parcelflow_test'@'%';
