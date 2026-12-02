-- =============================================================================
-- SentinelX AI — Development & Staging Seed Data
-- Demo password for all seeded accounts: SentinelX123!
-- =============================================================================

INSERT INTO users (id, email, full_name, password_hash, role, is_active, created_at, updated_at)
VALUES
    (
        '00000000-0000-0000-0000-000000000001',
        'admin@sentinelx.local',
        'Abdullah Hammad (Admin)',
        'scrypt$94b2e003849b779ec32fec229131ef53$0e6336e05febd3a87d60d7611e2b8ec7f155fa2642bbdddb9b1809e55e6352fe264ba38a98f7a66e21c652dc5e7d52a056c94557143f35b4de08c1a5902e02c8',
        'admin',
        TRUE,
        NOW(),
        NOW()
    ),
    (
        '00000000-0000-0000-0000-000000000002',
        'analyst@sentinelx.local',
        'SOC Analyst',
        'scrypt$94b2e003849b779ec32fec229131ef53$0e6336e05febd3a87d60d7611e2b8ec7f155fa2642bbdddb9b1809e55e6352fe264ba38a98f7a66e21c652dc5e7d52a056c94557143f35b4de08c1a5902e02c8',
        'analyst',
        TRUE,
        NOW(),
        NOW()
    ),
    (
        '00000000-0000-0000-0000-000000000003',
        'viewer@sentinelx.local',
        'SOC Viewer',
        'scrypt$94b2e003849b779ec32fec229131ef53$0e6336e05febd3a87d60d7611e2b8ec7f155fa2642bbdddb9b1809e55e6352fe264ba38a98f7a66e21c652dc5e7d52a056c94557143f35b4de08c1a5902e02c8',
        'viewer',
        TRUE,
        NOW(),
        NOW()
    )
ON CONFLICT (email) DO NOTHING;
