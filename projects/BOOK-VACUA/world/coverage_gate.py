"""Coverage floor gate for the world package.

The gate compares one measured total with one recorded floor. Tests must keep
the total at or above the floor. To lower the floor, change the file in a
reviewed commit that says why. This gate measures nothing itself.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLOOR = HERE / 'coverage-floor.json'


def floor(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if type(data) is not dict or set(data) != {'total'}:
        raise ValueError('the floor file needs one field: total')
    if type(data['total']) is not int or not 0 <= data['total'] <= 100:
        raise ValueError('total must be an integer from 0 to 100')
    return data['total']


def main(argv=None):
    parser = argparse.ArgumentParser(description='Hold the world coverage floor.')
    parser.add_argument('--total', required=True, help='measured total percent, from coverage report --format=total')
    parser.add_argument('--floor', default=str(FLOOR), help='path to the floor file')
    args = parser.parse_args(argv)
    try:
        total = int(args.total)
    except ValueError:
        print('coverage gate could not read the total: ' + repr(args.total))
        return 1
    if not 0 <= total <= 100:
        print('coverage gate needs a total from 0 to 100: ' + str(total))
        return 1
    try:
        low = floor(args.floor)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print('coverage gate could not read the floor: ' + type(exc).__name__)
        return 1
    if total < low:
        print('coverage fell to ' + str(total) + ' percent; the floor is ' + str(low) + ' percent.')
        print('Add tests. To lower the floor, change coverage-floor.json in a reviewed commit and say why.')
        return 1
    print('coverage ' + str(total) + ' percent holds the floor of ' + str(low) + ' percent.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
