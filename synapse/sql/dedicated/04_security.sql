-- ============================================================================
-- Warehouse access control (dedicated SQL pool). Principals are Microsoft Entra ID groups.
-- Replace the group display names with the groups created by infra/02_security.sh.
-- ============================================================================
CREATE USER [sg-retail-analysts]  FROM EXTERNAL PROVIDER;
CREATE USER [sg-retail-engineers] FROM EXTERNAL PROVIDER;
GO
CREATE ROLE role_analyst;
CREATE ROLE role_engineer;
GO
EXEC sp_addrolemember 'role_analyst',  'sg-retail-analysts';
EXEC sp_addrolemember 'role_engineer', 'sg-retail-engineers';
GO

-- Analysts: read the dimensional model only (never staging or ops)
GRANT SELECT ON SCHEMA::dw  TO role_analyst;
DENY  SELECT ON SCHEMA::stg TO role_analyst;
DENY  SELECT ON SCHEMA::ops TO role_analyst;

-- Engineers: operate the load
GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::stg TO role_engineer;
GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dw  TO role_engineer;
GRANT SELECT, INSERT                 ON SCHEMA::ops TO role_engineer;
GRANT EXECUTE ON SCHEMA::ops TO role_engineer;
GRANT ALTER   ON SCHEMA::stg TO role_engineer;   -- TRUNCATE needs ALTER
GRANT ALTER   ON SCHEMA::dw  TO role_engineer;
GRANT ADMINISTER DATABASE BULK OPERATIONS TO role_engineer;  -- COPY INTO
GO

-- Dynamic data masking: customer identifiers are pseudonymous but still masked for analysts
ALTER TABLE dw.dim_customer ALTER COLUMN customer_id
    ADD MASKED WITH (FUNCTION = 'partial(1, "XXXX", 0)');
-- engineers (and anyone with UNMASK) see the real value
GRANT UNMASK TO role_engineer;
GO
