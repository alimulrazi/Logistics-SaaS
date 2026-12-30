-- Run once as the PostgreSQL superuser. Demo passwords: change them anywhere real.
CREATE ROLE owner    LOGIN PASSWORD 'owner_password' NOSUPERUSER NOBYPASSRLS;
CREATE ROLE app_user LOGIN PASSWORD 'app_password'   NOSUPERUSER NOBYPASSRLS;
CREATE DATABASE logistics      OWNER owner;
CREATE DATABASE logistics_test OWNER owner;

-- gen_random_uuid() is built in from PostgreSQL 13; PostgreSQL 12 needs pgcrypto.
\connect logistics
CREATE EXTENSION IF NOT EXISTS pgcrypto;
\connect logistics_test
CREATE EXTENSION IF NOT EXISTS pgcrypto;
