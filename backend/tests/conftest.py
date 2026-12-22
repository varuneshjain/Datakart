import os

# Tests must never use the real database, so these fake values
# replace the ones in backend/.env before the app is loaded.
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://test:test@127.0.0.1:1/test"
os.environ["SUPABASE_URL"] = "https://test-project.supabase.co"
