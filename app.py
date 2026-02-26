"""
pip freeze / pip list - вывести весь набор пакетов 
pip install название_пакета - установка
pip uninstall название_пакета - удаление

python3 -m venv env - установка виртуального окружения
source env/bin/activate - активация виртуального окружения 

pip freeze > requirements.txt - создать файл зависимости
pip install -r requirements.txt -- установка пакетов из файла зависимости

pip install psycopg2-binary
pip install python-dotenv
pip install sqlalchemy
"""

import psycopg2
from dotenv import load_dotenv
import os
import pandas as pd

load_dotenv()

connection = psycopg2.connect(
    host = "localhost",
    database = "postgres",
    user = os.getenv("DATABASE_USER"),
    password = os.getenv("DATABASE_PASSWORD"),
    port = 5432
)

cursor = connection.cursor()

cursor.execute("set search_path to sbx")

dsn = "postgresql://{user}:{password}@localhost:5432/postgres".format(
    user=os.getenv("DATABASE_USER"),
    password=os.getenv("DATABASE_PASSWORD")
)

# df = pd.read_csv("store/data.csv")
# df.to_sql(name="tmp_auto", con=dsn, schema="sbx", if_exists="replace")

COLUMNS = ["model","transmission","body_type","drive_type",
"color","production_year","auto_key","engine_capacity",
"horsepower","engine_type","price","milage"]

# создайть функцию csv2sql 
# которая получает путь к CSV файлу и название таблицы и 
# грузит данные этого файла в указанную таблицу

def csv2sql(path, table_name):
    df = pd.read_csv(path)
    df.to_sql(name=table_name, con=dsn, schema="sbx", if_exists="replace", index=False)

# csv2sql("store/data.csv", "tmp_auto")

def create_auto_hist():
    cursor.execute("""
        create table if not exists sbx.auto_hist(
            id serial primary key, 
            model varchar(128), 
            transmission varchar(128), 
            body_type varchar(128),
            drive_type varchar(128), 
            color varchar(128), 
            production_year integer, 
            auto_key integer, 
            engine_capacity numeric(3,1), 
            horsepower integer, 
            engine_type varchar(128), 
            price integer, 
            milage integer,
            deleted_flg integer default 0,
            start_dttm timestamp default current_timestamp,
            end_dttm timestamp default ('5999-12-31 23:59:59'::timestamp)
        )
    """)
    connection.commit()

# creat_auto_hist()

# записи, которые есть в tmp_auto, но отсутствуют в auto_hist
def create_new_rows():

    # сгенерировать список полей для запроса
    query_columns = ',\n'.join([f"t1.{column}" for column in COLUMNS])

    cursor.execute(f"""
        create table sbx.tmp_new_rows as
            select
                {query_columns}
            from sbx.tmp_auto t1
            left join sbx.auto_hist t2
            on t1.auto_key = t2.auto_key
            where t2.id is null
    """)

    connection.commit()

# записи, которые есть в auto_hist, но отсутствуют в tmp_auto
def create_deleted_rows():

    # сгенерировать список полей для запроса
    query_columns = ',\n'.join([f"t1.{column}" for column in COLUMNS])

    cursor.execute(f"""
        create table sbx.tmp_deleted_rows as
            select
                {query_columns}
            from sbx.auto_hist t1
            left join sbx.tmp_auto t2
            on t1.auto_key = t2.auto_key
            where t2.auto_key is null
        """)

    connection.commit()

# запись есть в sbx.auto_hist и sbx.tmp_auto 
# но по одному (или нескольким) из бизнес полей есть различие
def create_updated_rows():
    # сгенерировать список полей для запроса
    query_columns = ',\n'.join([f"t1.{column}" for column in COLUMNS])

    condition = '\n or '.join([f"t1.{column} <> t2.{column}" for column in COLUMNS if column != "auto_key"])
        
    cursor.execute(f"""
        create table sbx.tmp_updated_rows as
            select
                {query_columns}
            from sbx.tmp_auto t1
            inner join sbx.auto_hist t2
            on t1.auto_key = t2.auto_key
            where {condition}
    """)

    connection.commit()



def update_auto_hist():
    new_rows_insert_columns = ',\n'.join([f"{column}" for column in COLUMNS])

# добавить скрипт, который добавляет в auto_hist 
# записи из sbx.tmp_new_row
    cursor.execute(f"""
        insert into sbx.auto_hist ({new_rows_insert_columns})
        select
            {new_rows_insert_columns}
        from sbx.tmp_new_rows
    """)

# для всех измененных записей указать end_dttm 
# текущий момент времени - 1 секунда
    cursor.execute(f"""
        update sbx.auto_hist
        set end_dttm = current_timestamp - interval '1 second'
        where auto_key in (select auto_key from sbx.tmp_updated_rows)
        and end_dttm = '5999-12-31 23:59:59'::timestamp
    """)

# написать два запроса для обработки удаленных объявлений 
# 1) указать end_dttm для удаленных записей 
# 2) добавить новую версию с deleted_flg = 1
    cursor.execute(f"""
        insert into sbx.auto_hist({new_rows_insert_columns})
        select
            {new_rows_insert_columns}
        from sbx.tmp_deleted_rows
    """)

    cursor.execute(f"""
        insert into sbx.auto_hist({new_rows_insert_columns}, deleted_flg)
        select
            {new_rows_insert_columns},
            1
        from sbx.tmp_deleted_rows
    """)

    connection.commit()



# создать функцию drop_tmp_tables, которая удаляет все временные таблицы\

def drop_tmp_tables():
    cursor.execute("drop table if exists sbx.tmp_auto")
    cursor.execute("drop table if exists sbx.tmp_new_rows")
    cursor.execute("drop table if exists sbx.tmp_deleted_rows")
    cursor.execute("drop table if exists sbx.tmp_updated_rows")

    connection.commit()


drop_tmp_tables()
create_auto_hist()
csv2sql("store/data_2.csv", "tmp_auto")
create_new_rows()
create_deleted_rows()
create_updated_rows()
update_auto_hist()