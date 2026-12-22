-- ==============================================================================
-- schema.sql — Table schema for the GCP + MySQL POC Task Tracker
-- Assumes database `poc_app_db` already exists and is selected (USE poc_app_db).
-- Safe to run multiple times (idempotent).
-- ==============================================================================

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
