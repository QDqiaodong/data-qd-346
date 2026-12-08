from pathlib import Path
from tempfile import TemporaryDirectory

from alert_groups import AlertGroups


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory) / 'alerts.sqlite'
        groups = AlertGroups(path, delay=5)
        groups.update('checkout', 'database', True, 10)
        groups.update('checkout', 'latency', True, 12)
        print('before deadline:', groups.flush(14))
        groups = AlertGroups(path, delay=5)
        batch, = groups.flush(15)
        print(f'batch {batch.batch_id}: {batch.group} {batch.active}')
        groups.acknowledge(batch.batch_id)
        print('unacknowledged:', groups.pending())


if __name__ == '__main__':
    main()
