from pathlib import Path
import zipfile

from django.core.management.base import BaseCommand, CommandError

from trades.services.market_archive import import_csv_to_archive, sync_archive_history
from trades.services.market_data import MarketDataError


class Command(BaseCommand):
    help = 'Sync multi-year 1m historical candles (plus 5m..1W Parquet rollups) from Binance Vision, Dukascopy, or CSV/ZIP.'

    def add_arguments(self, parser):
        parser.add_argument('symbol', help='Pair or symbol (e.g. EURUSD, XAUUSD, BTCUSDT, NAS100)')
        parser.add_argument('--from', dest='start_date', help='Start date YYYY-MM-DD (required unless --csv is used)')
        parser.add_argument('--to', dest='end_date', default=None, help='End date YYYY-MM-DD (defaults to now UTC)')
        parser.add_argument('--source', default='AUTO', choices=['AUTO', 'EXNESS', 'BINANCE_VISION', 'DUKASCOPY'])
        parser.add_argument('--csv', dest='csv_path', default=None, help='Optional local CSV or ZIP file (HistData/MT5/TV)')
        parser.add_argument('--timeframe', default='1min', help='Native timeframe of --csv file (default: 1min)')

    def handle(self, *args, **options):
        symbol = options['symbol']
        csv_path = options['csv_path']
        try:
            if csv_path:
                path = Path(csv_path)
                if not path.exists():
                    raise CommandError(f'File not found: {path}')
                if path.suffix.lower() == '.zip':
                    with zipfile.ZipFile(path) as zf:
                        csv_names = [n for n in zf.namelist() if n.lower().endswith(('.csv', '.txt'))]
                        if not csv_names:
                            raise CommandError('ZIP contains no CSV/TXT file.')
                        raw_text = zf.read(csv_names[0]).decode('utf-8', errors='replace')
                else:
                    raw_text = path.read_text(encoding='utf-8', errors='replace')
                meta = import_csv_to_archive(symbol, raw_text, base_tf=options['timeframe'])
            else:
                if not options['start_date']:
                    raise CommandError('--from YYYY-MM-DD is required when syncing from Binance Vision or Dukascopy.')
                self.stdout.write(f"Syncing {symbol} from {options['start_date']} to {options['end_date'] or 'now'} ({options['source']})...")
                meta = sync_archive_history(symbol, options['start_date'], options['end_date'], source=options['source'])
        except MarketDataError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Archive ready: {meta['symbol']} ({meta['source']}) | "
                f"timeframes={','.join(meta['available_timeframes'])} | "
                f"1m_bars={meta['counts'].get(meta['base_timeframe'], 0)} | "
                f"size={meta['size_mb']} MB"
            )
        )
