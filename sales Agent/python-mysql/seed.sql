-- Seed data for the Indian B2B AI Sales Agent (INR & 18% GST)
USE ai_sales_agent;

SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE agent_messages;
TRUNCATE TABLE activities;
TRUNCATE TABLE deals;
TRUNCATE TABLE products;
TRUNCATE TABLE accounts;
SET FOREIGN_KEY_CHECKS = 1;

INSERT INTO accounts (name, industry, segment, city, contact_name, contact_email, notes) VALUES
  ('Deccan Freight Pvt Ltd', 'Logistics', 'Enterprise', 'Mumbai', 'Rohan Deshmukh', 'rohan@deccanfreight.in', 'Expanding fleet sales team across Maharashtra and Gujarat. Needs 18% GST proforma invoice before PO release.'),
  ('Narmada MedTech', 'Healthcare Tech', 'Enterprise', 'Hyderabad', 'Ananya Reddy', 'ananya@narmadamedtech.in', 'Prefers NEFT milestone billing linked to hospital onboarding.'),
  ('Vayu Automation', 'Manufacturing', 'Mid-Market', 'Pune', 'Siddharth Kulkarni', 'siddharth@vayuautomation.in', 'Evaluating dealer CRM rollout across 14 channel distributors.'),
  ('Sahyadri Retail Co.', 'Retail & FMCG', 'Mid-Market', 'Bengaluru', 'Priya Nair', 'priya@sahyadriretail.in', 'Wants Hindi & English WhatsApp quote follow-up templates.'),
  ('Kaveri Textiles', 'Apparel & Exports', 'SMB', 'Chennai', 'Karthik Sundaram', 'karthik@kaveritextiles.in', 'CFO prefers quarterly GST invoicing over an annual lock-in.'),
  ('Aravalli FinServe', 'BFSI', 'Enterprise', 'Gurugram', 'Meera Joshi', 'meera@aravallifinserve.in', 'Looking for branch-level pipeline visibility across NCR.');

INSERT INTO products (sku, name, category, unit_price, billing_unit, description) VALUES
  ('IN-CORE-01', 'India Core CRM', 'Platform', 240000, 'Per year', 'Pipeline, GST quotes, and INR reporting for up to 15 sales reps.'),
  ('IN-ENT-02', 'Bharat Enterprise Suite', 'Platform', 680000, 'Per year', 'Multi-region forecasting, approvals, and unlimited seats for Indian B2B teams.'),
  ('IN-WA-03', 'WhatsApp Follow-Up Pack', 'Add-on', 95000, 'Per year', 'Automated WhatsApp quote reminders and Hindi/English reply templates.'),
  ('IN-ONB-04', 'On-Site Enablement Sprint', 'Services', 65000, 'One-time', 'Two-day team setup, data import, and playbook coaching in your city.'),
  ('IN-STR-05', 'RevOps Strategy Retainer', 'Services', 45000, 'Per month', 'Monthly funnel reviews, territory planning, and close-rate coaching.');

INSERT INTO deals (account_id, title, stage, amount, probability, expected_close_date, owner_name, next_step) VALUES
  ((SELECT id FROM accounts WHERE name = 'Deccan Freight Pvt Ltd'), 'West Zone Freight Sales Rollout', 'Negotiation', 680000, 80, '2026-12-28', 'Aarav Sharma', 'Confirm 18% GST proforma invoice and PO release with Rohan.'),
  ((SELECT id FROM accounts WHERE name = 'Narmada MedTech'), 'South India Hospital Network', 'Proposal', 920000, 60, '2027-01-12', 'Aarav Sharma', 'Share final discount slab and NEFT payment milestones.'),
  ((SELECT id FROM accounts WHERE name = 'Sahyadri Retail Co.'), 'Festive Distributor Follow-Up Suite', 'Proposal', 335000, 60, '2026-12-30', 'Aarav Sharma', 'Demo Hindi & English WhatsApp quote templates with Priya.'),
  ((SELECT id FROM accounts WHERE name = 'Vayu Automation'), 'Dealer Channel CRM Pilot', 'Qualified', 240000, 35, '2027-01-24', 'Aarav Sharma', 'Arrange technical call with Pune factory sales head.'),
  ((SELECT id FROM accounts WHERE name = 'Aravalli FinServe'), 'NCR Branch Pipeline Hub', 'Lead', 540000, 15, '2027-02-15', 'Aarav Sharma', 'Send BFSI case study ahead of Gurugram discovery meeting.'),
  ((SELECT id FROM accounts WHERE name = 'Kaveri Textiles'), 'Export Sales Team Plan', 'Closed Won', 264000, 100, '2026-12-09', 'Aarav Sharma', 'Collect GST certificate and kick off onboarding.'),
  ((SELECT id FROM accounts WHERE name = 'Vayu Automation'), 'Pune On-Site Enablement Sprint', 'Closed Won', 65000, 100, '2026-12-04', 'Aarav Sharma', 'Complete team training handover deck.');

INSERT INTO activities (account_id, deal_id, activity_type, subject, due_date, status, notes) VALUES
  ((SELECT id FROM accounts WHERE name = 'Deccan Freight Pvt Ltd'), (SELECT id FROM deals WHERE title = 'West Zone Freight Sales Rollout'), 'Email', 'Send revised 18% GST proforma invoice', '2026-12-20', 'Open', 'Include GSTIN details and annual billing breakup.'),
  ((SELECT id FROM accounts WHERE name = 'Sahyadri Retail Co.'), (SELECT id FROM deals WHERE title = 'Festive Distributor Follow-Up Suite'), 'WhatsApp', 'Share Hindi & English quote reminder demo', '2026-12-22', 'Open', 'Follow up with Priya Nair before year-end.'),
  ((SELECT id FROM accounts WHERE name = 'Narmada MedTech'), (SELECT id FROM deals WHERE title = 'South India Hospital Network'), 'Meeting', 'Review NEFT milestone payment schedule', '2026-12-27', 'Open', 'Finance and procurement teams attending.');

INSERT INTO agent_messages (role, content, steps_json) VALUES
  (
    'user',
    'Prepare a quote for Deccan Freight with Bharat Enterprise Suite + WhatsApp Follow-Up Pack including 18% GST, and tell me who to follow up with.',
    NULL
  ),
  (
    'assistant',
    'Here is the ready-to-share annual quotation for **Deccan Freight Pvt Ltd (Mumbai)**:\n\n| Item | Billing | Amount (INR) |\n| --- | --- | --- |\n| Bharat Enterprise Suite (`IN-ENT-02`) | Per year | ₹6,80,000 |\n| WhatsApp Follow-Up Pack (`IN-WA-03`) | Per year | ₹95,000 |\n| Subtotal | Excl. GST | ₹7,75,000 |\n| GST (18%) | Standard SaaS | ₹1,39,500 |\n| **Total Payable** | **Annual** | **₹9,14,500** |\n\n**Next follow-up:** Contact **Rohan Deshmukh** (`rohan@deccanfreight.in`) to confirm the signed PO and GSTIN details before the **Dec 28, 2026** expected close date.',
    JSON_ARRAY(
      JSON_OBJECT('step', 1, 'action', 'Checked product catalog', 'input_summary', 'Bharat Enterprise Suite & WhatsApp Pack', 'result_summary', '₹6,80,000 + ₹95,000'),
      JSON_OBJECT('step', 2, 'action', 'Searched accounts', 'input_summary', 'Deccan Freight Pvt Ltd', 'result_summary', 'Rohan Deshmukh · Mumbai'),
      JSON_OBJECT('step', 3, 'action', 'Calculated GST quote', 'input_summary', '₹7,75,000 + 18% GST', 'result_summary', 'Total payable ₹9,14,500')
    )
  );
