"""Пересчёт модели T-Delivery. Python 3, без зависимостей. Пример: python3 capacity.py --orders 2000000 --gps 4"""
import argparse
import csv
import sys
import math

def calculate(n, gps, couriers):
    r = n / 86400
    peak = 4 * r
    flash = 100 * r
    return [n, r, peak, flash, r * 15, peak * 15, max(10000, peak * 15),
            flash * 15, peak * 12, peak * 1500, peak * 2100, couriers / gps,
            peak * 720 / couriers, n * 8000 / 1e9, n * 8000 * 90 * 1.5 * 3 / 1e12,
            math.ceil(peak * 720 / 1.4), peak * 12 * 600 * 600 * 3 / 1e9]

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--orders', type=int, nargs='+', default=[1500000,3000000,5000000])
    p.add_argument('--gps', type=float, default=3)
    p.add_argument('--couriers', type=int, default=50000)
    a = p.parse_args()
    if min(*a.orders, a.gps, a.couriers) <= 0:
        p.error('Нужны положительные параметры')
    out = csv.writer(sys.stdout,lineterminator='\n')
    out.writerow('orders_day order_rps peak_rps flash_rps search_avg_rps search_4x_rps search_test_rps search_100x_rps events_peak_s active_25min active_35min gps_s batch_needed_12min data_GB_day hot_TB_90d_3copies couriers_needed_1.4 queue_GB_10min_3copies'.split())
    for n in a.orders:
        out.writerow([round(x,4) for x in calculate(n, a.gps, a.couriers)])
