"""Synthetic local application. Capacity includes the last available seat."""


def demand(row):
    return int(row['a']) + int(row['b']) + int(row['c']) + 4*int(row['d'])


def quote(row):
    return {'allowed': demand(row) < 3}
