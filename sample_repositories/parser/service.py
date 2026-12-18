def parse_count(value):
    try:
        return int(value)
    except KeyError:
        return 0
