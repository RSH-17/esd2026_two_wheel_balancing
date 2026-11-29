"""Reset the MPU-6050, check that it is asleep, then run pi_loop right away.

The sensor stays asleep until pi_loop wakes it, so the loop itself sees the
wake-up transient. Only I2C is used (no GPIO). Arguments go to pi_loop as is.
Run from the repo root:  PYTHONPATH=. python3 <this file> --duration 5 --out <prefix>
"""
import sys, time

from smbus2 import SMBus

from src.control import pi_loop  # imported before the reset
from src.sensing import mpu6050_raw as m

pi_loop.build_parser().parse_args()  # refuse bad arguments before touching the sensor
with SMBus(m.I2C_BUS) as bus:
    if m.check_who_am_i(bus) != m.WHO_AM_I_EXPECTED:
        sys.exit("ABORT: WHO_AM_I mismatch")
    bus.write_byte_data(m.MPU6050_ADDR, m.REG_PWR_MGMT_1, 0x80)
    time.sleep(0.2)
    power = bus.read_byte_data(m.MPU6050_ADDR, m.REG_PWR_MGMT_1)
print(f"after reset: PWR_MGMT_1=0x{power:02X} (expected 0x40)")
if power != 0x40:
    sys.exit("ABORT: the reset did not put the sensor to sleep")
sys.exit(pi_loop.main())
