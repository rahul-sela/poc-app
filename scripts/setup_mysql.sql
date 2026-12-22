-- ==============================================================================
-- scripts/setup_mysql.sql — End-to-End MySQL Setup Script (Reference)
--
-- IMPORTANT: Run the CREATE USER block that matches YOUR scenario and replace
-- the placeholders (<STRONG_PASSWORD>, <APP_VM_INTERNAL_IP>) before running.
-- Tested with MySQL 8.0 and MySQL 8.4.
-- ==============================================================================

-- 1. Create the application database (UTF-8 full Unicode support)
CREATE DATABASE IF NOT EXISTS poc_app_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

-- 2. Create the application user (PICK ONLY THE BLOCK FOR YOUR SCENARIO)

-- [SCENARIO 1: Single VM — app and MySQL on the same VM]
-- Allows connections from localhost / 127.0.0.1 only.
CREATE USER IF NOT EXISTS 'poc_user'@'127.0.0.1' IDENTIFIED BY '<STRONG_PASSWORD>';
CREATE USER IF NOT EXISTS 'poc_user'@'localhost' IDENTIFIED BY '<STRONG_PASSWORD>';
GRANT SELECT, INSERT, UPDATE, DELETE ON poc_app_db.* TO 'poc_user'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON poc_app_db.* TO 'poc_user'@'localhost';

-- [SCENARIO 2: Two VMs — replace 10.128.0.2 with your App VM INTERNAL IP]
-- Restricts access strictly to the App VM internal IP (least privilege).
-- CREATE USER IF NOT EXISTS 'poc_user'@'10.128.0.2' IDENTIFIED BY '<STRONG_PASSWORD>';
-- GRANT SELECT, INSERT, UPDATE, DELETE ON poc_app_db.* TO 'poc_user'@'10.128.0.2';

-- [SCENARIO 3: Cloud SQL — usually created via gcloud or Console, or '%' with IAM/VPC control]
-- CREATE USER IF NOT EXISTS 'poc_user'@'%' IDENTIFIED BY '<STRONG_PASSWORD>';
-- GRANT SELECT, INSERT, UPDATE, DELETE ON poc_app_db.* TO 'poc_user'@'%';

FLUSH PRIVILEGES;

-- 3. Switch to the application database and create the table
USE poc_app_db;

CREATE TABLE IF NOT EXISTS tasks (
    id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    title       VARCHAR(120) NOT NULL,
    description TEXT NULL,
    status      ENUM('pending', 'in_progress', 'done') NOT NULL DEFAULT 'pending',
    priority    ENUM('low', 'medium', 'high') NOT NULL DEFAULT 'medium',
    source_host VARCHAR(120) NULL COMMENT 'App VM hostname that created this task',
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_tasks_status (status),
    INDEX idx_tasks_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Insert optional sample rows (run once; skip if already populated)
INSERT INTO tasks (title, description, status, priority, source_host)
VALUES
    ('Verify MySQL connectivity', 'Confirm the Flask app connects and reads from MySQL.', 'done', 'high', 'mysql-setup'),
    ('Test CRUD operations', 'Create, update status, and delete a task from the web UI.', 'in_progress', 'medium', 'mysql-setup'),
    ('Capture POC screenshots', 'Record browser UI, /health JSON, and MySQL query output.', 'pending', 'low', 'mysql-setup');

-- 5. Quick verification queries
SHOW DATABASES;
SELECT user, host, plugin FROM mysql.user WHERE user = 'poc_user';
SHOW GRANTS FOR 'poc_user'@'127.0.0.1';
SHOW TABLES;
SELECT id, title, status, priority, source_host FROM tasks;
