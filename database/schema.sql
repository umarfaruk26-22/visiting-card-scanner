-- Smart Visiting Card Scanner & Contact Management System
-- MySQL Schema (XAMPP / MariaDB / MySQL 8+ compatible)

CREATE DATABASE IF NOT EXISTS `visiting_card_scanner`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `visiting_card_scanner`;

-- 1. Users table
CREATE TABLE IF NOT EXISTS `users` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `username` VARCHAR(64) NOT NULL,
  `email` VARCHAR(160) NOT NULL,
  `full_name` VARCHAR(120) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `role` VARCHAR(32) NOT NULL DEFAULT 'admin',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_users_username` (`username`),
  UNIQUE KEY `uq_users_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Scan Sessions table
CREATE TABLE IF NOT EXISTS `scan_sessions` (
  `id` CHAR(36) NOT NULL,
  `user_id` INT UNSIGNED NOT NULL,
  `status` VARCHAR(40) NOT NULL DEFAULT 'created',
  `ocr_status` VARCHAR(30) NOT NULL DEFAULT 'pending',
  `image_count` INT NOT NULL DEFAULT 0,
  `quality_warnings` LONGTEXT NULL,
  `raw_ocr_json` LONGTEXT NULL,
  `extracted_json` LONGTEXT NULL,
  `conflicts_json` LONGTEXT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_scan_sessions_user_id` (`user_id`),
  KEY `idx_scan_sessions_status` (`status`),
  KEY `idx_scan_sessions_created_at` (`created_at`),
  CONSTRAINT `fk_scan_sessions_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Visiting Cards table (Fixed columns for every predefined field)
CREATE TABLE IF NOT EXISTS `visiting_cards` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `session_id` CHAR(36) NULL,
  `created_by` INT UNSIGNED NOT NULL,

  -- Personal Information
  `full_name` VARCHAR(160) NULL,
  `designation` VARCHAR(160) NULL,
  `company_name` VARCHAR(200) NULL,

  -- Contact Information (VARCHAR to preserve +91 and leading zeros)
  `mobile_number` VARCHAR(32) NULL,
  `alternate_number` VARCHAR(32) NULL,
  `whatsapp_number` VARCHAR(32) NULL,
  `email` VARCHAR(180) NULL,
  `alternate_email` VARCHAR(180) NULL,

  -- Business Information
  `website` VARCHAR(255) NULL,
  `address` TEXT NULL,
  `city` VARCHAR(100) NULL,
  `state` VARCHAR(100) NULL,
  `country` VARCHAR(100) NULL,
  `pincode` VARCHAR(20) NULL,
  `gst_number` VARCHAR(25) NULL,

  -- Social Media
  `linkedin` VARCHAR(255) NULL,
  `instagram` VARCHAR(255) NULL,
  `facebook` VARCHAR(255) NULL,

  -- Additional & System Information
  `other_details` TEXT NULL,
  `raw_ocr_text` LONGTEXT NULL,
  `field_confidence_json` LONGTEXT NULL,
  `verification_status` VARCHAR(32) NOT NULL DEFAULT 'pending_verification',
  `ocr_status` VARCHAR(32) NOT NULL DEFAULT 'success',
  `scan_date` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

  PRIMARY KEY (`id`),
  KEY `idx_vc_session_id` (`session_id`),
  KEY `idx_vc_created_by` (`created_by`),
  KEY `idx_vc_full_name` (`full_name`),
  KEY `idx_vc_company_name` (`company_name`),
  KEY `idx_vc_mobile_number` (`mobile_number`),
  KEY `idx_vc_alternate_number` (`alternate_number`),
  KEY `idx_vc_whatsapp_number` (`whatsapp_number`),
  KEY `idx_vc_email` (`email`),
  KEY `idx_vc_alternate_email` (`alternate_email`),
  KEY `idx_vc_verification_status` (`verification_status`),
  KEY `idx_vc_scan_date` (`scan_date`),
  CONSTRAINT `fk_visiting_cards_session`
    FOREIGN KEY (`session_id`) REFERENCES `scan_sessions` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT `fk_visiting_cards_user`
    FOREIGN KEY (`created_by`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Card Images table (supports front, back, and multiple additional images)
CREATE TABLE IF NOT EXISTS `card_images` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `session_id` CHAR(36) NOT NULL,
  `card_id` INT UNSIGNED NULL,
  `side` VARCHAR(24) NOT NULL DEFAULT 'front',
  `original_filename` VARCHAR(255) NOT NULL,
  `stored_filename` VARCHAR(255) NOT NULL,
  `original_path` VARCHAR(500) NOT NULL,
  `processed_path` VARCHAR(500) NULL,
  `mime_type` VARCHAR(64) NOT NULL,
  `file_size_bytes` INT UNSIGNED NOT NULL DEFAULT 0,
  `width` INT UNSIGNED NOT NULL DEFAULT 0,
  `height` INT UNSIGNED NOT NULL DEFAULT 0,
  `blur_score` DOUBLE NULL,
  `quality_status` VARCHAR(24) NOT NULL DEFAULT 'pending',
  `quality_message` TEXT NULL,
  `ocr_text` LONGTEXT NULL,
  `ocr_confidence` DOUBLE NULL,
  `ocr_boxes_json` LONGTEXT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_card_images_session_id` (`session_id`),
  KEY `idx_card_images_card_id` (`card_id`),
  KEY `idx_card_images_side` (`side`),
  CONSTRAINT `fk_card_images_session`
    FOREIGN KEY (`session_id`) REFERENCES `scan_sessions` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_card_images_card`
    FOREIGN KEY (`card_id`) REFERENCES `visiting_cards` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Scan History table
CREATE TABLE IF NOT EXISTS `scan_history` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `session_id` CHAR(36) NOT NULL,
  `card_id` INT UNSIGNED NULL,
  `user_id` INT UNSIGNED NOT NULL,
  `action` VARCHAR(48) NOT NULL,
  `ocr_status` VARCHAR(32) NOT NULL,
  `avg_confidence` DOUBLE NULL,
  `processing_ms` INT UNSIGNED NULL,
  `error_message` TEXT NULL,
  `details_json` LONGTEXT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_scan_history_session_id` (`session_id`),
  KEY `idx_scan_history_card_id` (`card_id`),
  KEY `idx_scan_history_user_id` (`user_id`),
  KEY `idx_scan_history_ocr_status` (`ocr_status`),
  KEY `idx_scan_history_created_at` (`created_at`),
  CONSTRAINT `fk_scan_history_session`
    FOREIGN KEY (`session_id`) REFERENCES `scan_sessions` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_scan_history_card`
    FOREIGN KEY (`card_id`) REFERENCES `visiting_cards` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT `fk_scan_history_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Application Settings table
CREATE TABLE IF NOT EXISTS `app_settings` (
  `setting_key` VARCHAR(80) NOT NULL,
  `setting_value` TEXT NOT NULL,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`setting_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
