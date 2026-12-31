from django.core.management.base import BaseCommand
from django.db import transaction

from trades.models import BacktestCandle, BacktestDataset, BacktestSession
from trades.services.market_data import is_fx_market_open, is_fx_or_metal_symbol


class Command(BaseCommand):
    help = 'Remove off-hours weekend/holiday indicative quotes from stored FX/metal BacktestDatasets.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Report counts of closed-session bars without deleting anything.',
        )

    def handle(self, *args, **options):
        dry_run = bool(options.get('dry_run'))
        datasets = BacktestDataset.objects.filter(provider__in=['TWELVE_DATA', 'ARCHIVE']).order_by('id')
        total_removed = 0

        for ds in datasets:
            if not is_fx_or_metal_symbol(ds.symbol, ds.provider):
                continue
            rows = list(BacktestCandle.objects.filter(dataset=ds).order_by('time').values_list('id', 'time'))
            bad_ids = [cid for cid, ts in rows if not is_fx_market_open(int(ts))]
            if not bad_ids:
                self.stdout.write(f'Dataset {ds.id} ({ds.symbol} {ds.timeframe}): clean ({len(rows)} bars)')
                continue

            kept_times = [int(ts) for cid, ts in rows if is_fx_market_open(int(ts))]
            self.stdout.write(
                f'Dataset {ds.id} ({ds.symbol} {ds.timeframe}): {len(bad_ids)} off-hours bars to remove '
                f'({len(rows)} -> {len(kept_times)})'
            )
            total_removed += len(bad_ids)
            if dry_run:
                continue

            with transaction.atomic():
                # Record each linked session's current candle timestamp so its replay cursor stays anchored
                session_anchors: list[tuple[BacktestSession, int]] = []
                for sess in BacktestSession.objects.filter(dataset=ds):
                    idx = max(0, min(len(rows) - 1, int(sess.cursor_index))) if rows else 0
                    anchor_ts = int(rows[idx][1]) if rows else 0
                    session_anchors.append((sess, anchor_ts))

                BacktestCandle.objects.filter(id__in=bad_ids).delete()
                if kept_times:
                    ds.start_time = kept_times[0]
                    ds.end_time = kept_times[-1]
                    ds.candles_count = len(kept_times)
                else:
                    ds.start_time = None
                    ds.end_time = None
                    ds.candles_count = 0
                ds.save(update_fields=['start_time', 'end_time', 'candles_count'])

                for sess, anchor_ts in session_anchors:
                    if not kept_times:
                        new_idx = 0
                    else:
                        new_idx = 0
                        for i, t in enumerate(kept_times):
                            if t <= anchor_ts:
                                new_idx = i
                            else:
                                break
                    if new_idx != sess.cursor_index:
                        sess.cursor_index = new_idx
                        sess.save(update_fields=['cursor_index', 'updated_at'])
                        self.stdout.write(
                            f'  Anchored session {sess.id} ({sess.name}) -> cursor_index={new_idx} (ts={kept_times[new_idx]})'
                        )

        mode = 'DRY RUN' if dry_run else 'DONE'
        self.stdout.write(self.style.SUCCESS(f'[{mode}] Total off-hours FX/metal bars: {total_removed}'))
