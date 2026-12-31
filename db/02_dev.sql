-- Temporary user, used until Feature 6 (sign up and login) exists. Gets id 1.
INSERT INTO users (email, password_hash) VALUES ('dev@local', 'no-login');
-- Separate database for the tests, so tests never touch your own data.
CREATE DATABASE codeagent_test;
