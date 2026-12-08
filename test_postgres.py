import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

database_url = os.getenv("DATABASE_URL")

if not database_url:
    print("DATABASE_URL not found in .env")
else:
    try:
        engine = create_engine(database_url)

        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT current_database()")
            )
            print("PostgreSQL connected successfully!")
            print("Database:", result.scalar())

    except Exception as error:
        print("Connection failed:", type(error).__name__)
        print("Details:", str(error))