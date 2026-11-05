def test_transaction(hygiene_db):
    with hygiene_db.connect() as connection:
        with connection.transaction():
            connection.execute('CREATE TABLE sample(value integer)')
            connection.execute('INSERT INTO sample VALUES (%s)',(42,))
        assert connection.execute('SELECT value FROM sample').fetchone()['value']==42
