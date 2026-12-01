"""Check the pytest database guard before any application import or connection."""

import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    'application_db,test_db,allowed',
    [
        ('sectorwatch_test', 'sectorwatch_test', False),
        ('sectorwatch', '', False),
        ('sectorwatch', 'sectorwatch', False),
        ('sectorwatch', 'sectorwatch_production', False),
        ('sectorwatch', 'sectorwatch_test', True),
    ],
)
def test_guard_uses_dotenv_and_requires_separate_test_name(tmp_path, application_db, test_db, allowed):
    backend = Path(__file__).resolve().parents[1]
    (tmp_path / '.env').write_text(
        'DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/postgres\n'
        f'DB_NAME={application_db}\n'
        'JWT_SECRET=test-only-secret-with-24-characters\n'
        'DEMO_PASSWORD=test-password\n', encoding='utf-8',
    )
    env = {key: value for key, value in os.environ.items() if key.upper() not in {
        'DB_NAME', 'DATABASE_URL', 'JWT_SECRET', 'DEMO_PASSWORD', 'TEST_DB_NAME', 'SEED_ON_STARTUP'
    }}
    env['PYTHONPATH'] = str(backend)
    if test_db:
        env['TEST_DB_NAME'] = test_db
    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '--collect-only', '-q', str(backend / 'tests' / 'test_auth_service.py')],
        cwd=tmp_path, env=env, text=True, capture_output=True, timeout=30,
    )
    if allowed:
        assert result.returncode == 0, result.stderr
        assert '2 tests collected' in result.stdout
    else:
        assert result.returncode != 0
        assert 'TEST_DB_NAME' in result.stderr
