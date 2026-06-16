import asyncio
import os
import sys
import argparse
from datetime import datetime
import asyncpg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_DSN")
PGHOST = os.getenv("PGHOST", "127.0.0.1")
PGPORT = int(os.getenv("PGPORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE", "fishing_bot")
PGUSER = os.getenv("PGUSER", "postgres")
PGPASSWORD = os.getenv("PGPASSWORD", "postgres")

def get_connect_kwargs():
    if DATABASE_URL:
        return {"dsn": DATABASE_URL}
    return {
        "host": PGHOST,
        "port": PGPORT,
        "database": PGDATABASE,
        "user": PGUSER,
        "password": PGPASSWORD,
    }

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "migrations")

async def init_migrations_table(conn):
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ DEFAULT NOW()
        )
    """)

async def get_applied_migrations(conn):
    rows = await conn.fetch("SELECT version FROM schema_migrations ORDER BY version")
    return {row['version'] for row in rows}

def get_migration_files():
    if not os.path.exists(MIGRATIONS_DIR):
        os.makedirs(MIGRATIONS_DIR)
    files = [f for f in os.listdir(MIGRATIONS_DIR) if f.endswith('.sql')]
    return sorted(files)

EXPECTED_V001_TABLES = {
    'users', 'regions', 'fish_species', 'telegram_channels',
    'map_locations', 'posts', 'push_settings', 'map_location_candidates'
}

async def check_baseline_status(conn):
    rows = await conn.fetch("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public' 
          AND table_name = ANY($1::text[])
    """, list(EXPECTED_V001_TABLES))
    
    existing_tables = {row['table_name'] for row in rows}
    
    if not existing_tables:
        return "empty", set()
    
    if existing_tables == EXPECTED_V001_TABLES:
        return "full", set()
        
    missing = EXPECTED_V001_TABLES - existing_tables
    return "partial", missing

async def apply_migrations():
    print("Starting migrations...")
    kwargs = get_connect_kwargs()
    try:
        conn = await asyncpg.connect(**kwargs)
    except Exception as e:
        print(f"Failed to connect to db: {e}")
        sys.exit(1)
        
    try:
        # Obtain advisory lock to prevent concurrent migrations
        await conn.execute("SELECT pg_advisory_lock(1337)")
        await init_migrations_table(conn)
        applied = await get_applied_migrations(conn)
        files = get_migration_files()
        
        status, missing = await check_baseline_status(conn)
        
        for f in files:
            version = f.split('__')[0]
            if version in applied:
                continue
            
            filepath = os.path.join(MIGRATIONS_DIR, f)
            print(f"Applying {f}...")
            
            with open(filepath, 'r', encoding='utf-8') as file:
                sql = file.read()
                
            async with conn.transaction():
                if version == "V001":
                    if status == "full":
                        print(f"Baseline detected (all tables exist). Skipping execution of {f}, marking as applied.")
                    elif status == "partial":
                        error_msg = f"Partial schema detected! Missing tables: {', '.join(missing)}. Aborting baseline."
                        print(error_msg)
                        raise Exception(error_msg)
                    else:
                        await conn.execute(sql)
                else:
                    await conn.execute(sql)
                
                await conn.execute("INSERT INTO schema_migrations (version) VALUES ($1)", version)
                print(f"Migration {f} applied successfully.")
                
        print("All migrations applied successfully.")
    finally:
        await conn.execute("SELECT pg_advisory_unlock(1337)")
        await conn.close()

async def show_status():
    kwargs = get_connect_kwargs()
    try:
        conn = await asyncpg.connect(**kwargs)
    except Exception as e:
        print(f"Failed to connect to db: {e}")
        sys.exit(1)
        
    try:
        await init_migrations_table(conn)
        applied = await get_applied_migrations(conn)
        files = get_migration_files()
        
        print(f"{'Version':<10} | {'Status':<10} | {'File'}")
        print("-" * 50)
        
        for f in files:
            version = f.split('__')[0]
            status = "Applied" if version in applied else "Pending"
            print(f"{version:<10} | {status:<10} | {f}")
            
    finally:
        await conn.close()

def create_migration(name):
    if not os.path.exists(MIGRATIONS_DIR):
        os.makedirs(MIGRATIONS_DIR)
        
    files = get_migration_files()
    next_num = 1
    if files:
        last_file = files[-1]
        last_version = last_file.split('__')[0]
        if last_version.startswith('V'):
            try:
                next_num = int(last_version[1:]) + 1
            except ValueError:
                pass
                
    version = f"V{next_num:03d}"
    filename = f"{version}__{name}.sql"
    filepath = os.path.join(MIGRATIONS_DIR, filename)
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(f"-- {filename}\n-- Add your SQL here\n")
        
    print(f"Created migration file: {filepath}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PostgreSQL Migration Tool")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    apply_parser = subparsers.add_parser("apply", help="Apply pending migrations")
    status_parser = subparsers.add_parser("status", help="Show migration status")
    create_parser = subparsers.add_parser("create", help="Create a new migration")
    create_parser.add_argument("name", help="Name of the migration (e.g., add_new_table)")
    
    args = parser.parse_args()
    
    if args.command == "apply":
        asyncio.run(apply_migrations())
    elif args.command == "status":
        asyncio.run(show_status())
    elif args.command == "create":
        create_migration(args.name)
