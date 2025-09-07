------------------------------------------------------------
-- 1️⃣ INITIALIZATION PART
-- Create and populate base tables for a richer demo dataset
------------------------------------------------------------

-- Drop existing base tables
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS subscriptions;
DROP TABLE IF EXISTS subscription_events;
DROP TABLE IF EXISTS invoices;
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS marketing_touches;
DROP TABLE IF EXISTS support_tickets;

-- Create base tables
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT,
    segment TEXT
);

CREATE TABLE categories (
    category_id INTEGER PRIMARY KEY,
    category_name TEXT NOT NULL
);

CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    category_id INTEGER,
    price REAL NOT NULL,
    FOREIGN KEY (category_id) REFERENCES categories(category_id)
);

CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER,
    order_date DATE,
    channel TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id INTEGER,
    product_id INTEGER,
    quantity INTEGER,
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE subscriptions (
    subscription_id INTEGER PRIMARY KEY,
    customer_id INTEGER,
    plan TEXT,
    start_date DATE,
    status TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE subscription_events (
    event_id INTEGER PRIMARY KEY,
    subscription_id INTEGER,
    event_date DATE,
    event_type TEXT,
    FOREIGN KEY (subscription_id) REFERENCES subscriptions(subscription_id)
);

CREATE TABLE invoices (
    invoice_id INTEGER PRIMARY KEY,
    subscription_id INTEGER,
    invoice_date DATE,
    amount REAL,
    status TEXT,
    FOREIGN KEY (subscription_id) REFERENCES subscriptions(subscription_id)
);

CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY,
    invoice_id INTEGER,
    payment_date DATE,
    payment_method TEXT,
    amount REAL,
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id)
);

CREATE TABLE marketing_touches (
    touch_id INTEGER PRIMARY KEY,
    customer_id INTEGER,
    campaign TEXT,
    touch_date DATE,
    channel TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE support_tickets (
    ticket_id INTEGER PRIMARY KEY,
    customer_id INTEGER,
    opened_at DATE,
    resolved_at DATE,
    severity TEXT,
    status TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

-- Populate customers
INSERT INTO customers (name, country, segment) VALUES
('Alice', 'France', 'Enterprise'),
('Bob', 'UK', 'Enterprise'),
('Charlie', 'USA', 'SMB'),
('Diana', 'Germany', 'SMB'),
('Evan', 'USA', 'Consumer'),
('Fiona', 'Canada', 'Consumer');

-- Populate categories
INSERT INTO categories (category_name) VALUES
('Computing'),
('Audio'),
('Accessories'),
('Services');

-- Populate products
INSERT INTO products (product_name, category_id, price) VALUES
('Laptop Pro', 1, 2100),
('Mini Laptop', 1, 900),
('Wireless Headphones', 2, 250),
('Studio Headphones', 2, 480),
('Gaming Mouse', 3, 75),
('Mechanical Keyboard', 3, 140),
('Cloud Backup', 4, 35),
('Priority Support', 4, 80);

-- Populate orders
INSERT INTO orders (customer_id, order_date, channel) VALUES
(1, '2025-09-28', 'direct'),
(2, '2025-09-30', 'partner'),
(3, '2025-10-01', 'online'),
(4, '2025-10-03', 'direct'),
(5, '2025-10-05', 'online'),
(6, '2025-10-06', 'online'),
(1, '2025-10-07', 'partner'),
(3, '2025-10-08', 'direct');

-- Populate order items
INSERT INTO order_items (order_id, product_id, quantity) VALUES
(1, 1, 2),
(1, 7, 1),
(2, 2, 1),
(2, 3, 4),
(3, 5, 3),
(3, 6, 1),
(4, 1, 1),
(4, 4, 2),
(5, 7, 5),
(5, 8, 1),
(6, 2, 1),
(6, 5, 2),
(7, 3, 2),
(7, 6, 2),
(8, 1, 1),
(8, 7, 3);

-- Populate subscriptions
INSERT INTO subscriptions (customer_id, plan, start_date, status) VALUES
(1, 'Enterprise', '2025-07-01', 'active'),
(2, 'Enterprise', '2025-06-15', 'past_due'),
(3, 'Pro', '2025-05-20', 'active'),
(4, 'Pro', '2025-08-01', 'cancelled'),
(5, 'Starter', '2025-09-01', 'active');

-- Subscription events
INSERT INTO subscription_events (subscription_id, event_date, event_type) VALUES
(1, '2025-09-01', 'renewed'),
(1, '2025-10-01', 'renewed'),
(2, '2025-09-15', 'payment_failed'),
(2, '2025-10-01', 'dunning'),
(3, '2025-09-20', 'renewed'),
(4, '2025-09-10', 'churned'),
(5, '2025-09-30', 'renewed');

-- Invoices
INSERT INTO invoices (subscription_id, invoice_date, amount, status) VALUES
(1, '2025-09-01', 3000, 'paid'),
(1, '2025-10-01', 3000, 'paid'),
(2, '2025-09-15', 2900, 'open'),
(3, '2025-09-20', 1200, 'paid'),
(4, '2025-09-10', 1200, 'void'),
(5, '2025-09-30', 400, 'paid');

-- Payments
INSERT INTO payments (invoice_id, payment_date, payment_method, amount) VALUES
(1, '2025-09-02', 'wire', 3000),
(2, '2025-10-02', 'wire', 3000),
(4, '2025-09-21', 'card', 1200),
(6, '2025-10-02', 'card', 400);

-- Marketing touches
INSERT INTO marketing_touches (customer_id, campaign, touch_date, channel) VALUES
(1, 'Q3 Enterprise', '2025-08-15', 'email'),
(2, 'Q3 Enterprise', '2025-08-20', 'event'),
(3, 'Pro Launch', '2025-09-05', 'paid_social'),
(4, 'Pro Launch', '2025-09-06', 'email'),
(5, 'Starter Push', '2025-09-18', 'sms'),
(6, 'Starter Push', '2025-09-19', 'paid_social');

-- Support tickets
INSERT INTO support_tickets (customer_id, opened_at, resolved_at, severity, status) VALUES
(1, '2025-09-25', '2025-09-26', 'high', 'resolved'),
(2, '2025-09-27', NULL, 'critical', 'open'),
(3, '2025-09-28', '2025-09-29', 'medium', 'resolved'),
(5, '2025-09-30', '2025-10-02', 'low', 'resolved'),
(6, '2025-10-01', NULL, 'medium', 'open');
