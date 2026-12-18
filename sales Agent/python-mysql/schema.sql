-- MySQL 8+ schema for the AI Sales Agent (India · INR & GST)
-- Run via: mysql -u root -p < schema.sql   OR   python seed.py

CREATE DATABASE IF NOT EXISTS ai_sales_agent
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ai_sales_agent;

CREATE TABLE IF NOT EXISTS accounts (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(160) NOT NULL,
  industry VARCHAR(120) NOT NULL DEFAULT '',
  segment ENUM('Enterprise', 'Mid-Market', 'SMB') NOT NULL DEFAULT 'Mid-Market',
  city VARCHAR(100) NOT NULL DEFAULT '',
  contact_name VARCHAR(120) NOT NULL DEFAULT '',
  contact_email VARCHAR(160) NOT NULL DEFAULT '',
  notes TEXT,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_accounts_name (name),
  KEY idx_accounts_city (city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS products (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  sku VARCHAR(40) NOT NULL,
  name VARCHAR(160) NOT NULL,
  category VARCHAR(80) NOT NULL DEFAULT '',
  unit_price INT UNSIGNED NOT NULL DEFAULT 0,
  billing_unit ENUM('Per year', 'Per month', 'One-time') NOT NULL DEFAULT 'Per year',
  description TEXT,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_products_sku (sku)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS deals (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  account_id INT UNSIGNED NOT NULL,
  title VARCHAR(180) NOT NULL,
  stage ENUM('Lead', 'Qualified', 'Proposal', 'Negotiation', 'Closed Won', 'Closed Lost') NOT NULL DEFAULT 'Lead',
  amount INT UNSIGNED NOT NULL DEFAULT 0,
  probability TINYINT UNSIGNED NOT NULL DEFAULT 15,
  expected_close_date DATE NULL,
  owner_name VARCHAR(120) NOT NULL DEFAULT 'Aarav Sharma',
  next_step VARCHAR(255) NOT NULL DEFAULT '',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_deals_account_id (account_id),
  KEY idx_deals_stage (stage),
  KEY idx_deals_close_date (expected_close_date),
  CONSTRAINT fk_deals_account FOREIGN KEY (account_id)
    REFERENCES accounts (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS activities (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  account_id INT UNSIGNED NULL,
  deal_id INT UNSIGNED NULL,
  activity_type ENUM('Call', 'Email', 'Meeting', 'Follow-up', 'WhatsApp') NOT NULL DEFAULT 'Follow-up',
  subject VARCHAR(200) NOT NULL,
  due_date DATE NULL,
  status ENUM('Open', 'Completed') NOT NULL DEFAULT 'Open',
  notes TEXT,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_activities_status_due (status, due_date),
  CONSTRAINT fk_activities_account FOREIGN KEY (account_id)
    REFERENCES accounts (id) ON DELETE SET NULL,
  CONSTRAINT fk_activities_deal FOREIGN KEY (deal_id)
    REFERENCES deals (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS agent_messages (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  role ENUM('user', 'assistant') NOT NULL,
  content TEXT NOT NULL,
  steps_json JSON NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
