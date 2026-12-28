import importlib.util

if importlib.util.find_spec('pymysql') is not None:
    import pymysql

    pymysql.version_info = (2, 2, 8, "final", 0)
    pymysql.install_as_MySQLdb()
