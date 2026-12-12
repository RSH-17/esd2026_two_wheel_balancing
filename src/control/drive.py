"""Drive outputs.

NullDrive touches no GPIO. LgpioDrive drives the MDD3A inputs with lgpio
software PWM (decision 2026-11-30 02:24). Both offer write()/stop(); a real
driver also has estop() and close() (AGENTS.md section 3).

Pin map (MDD3A wiring, 2026-11-30): M1 = GPIO 12 (A) / 13 (B),
M2 = GPIO 18 (A) / 19 (B). A pin-level command p > 0 drives the A pin, p < 0
the B pin.

Sign (AGENTS.md 8-B: forward = +): write() takes u > 0 = wheel turns the
robot forward (+X). p = MOTOR_SIGN * u is applied here and nowhere else.
M2 (logs/experiments/2026-12-12-motor-open-loop.md, 3/3 valid runs): u_l -> left
wheel, u_r -> right wheel, and A-pin drive turned both wheels backward, so
MOTOR_SIGN = (-1, -1). Pin-level tools (tools/loopback.py) pass sign=(1, 1).

Stop paths (from the lgpio source, checked on pins by the loopback test):
  - normal stop / zero command: 0 % duty. Every pin always keeps an active
    0 % PWM so the lgpio PWM thread never sleeps (it sleeps up to 20 ms
    when no PWM is active).
  - direction change: the old pin is turned off, written LOW, then put back
    to 0 % PWM, before the new pin starts, so A and B are never HIGH together.
  - estop: PWM off, then LOW (turning PWM off alone can leave the pin HIGH).
    Latched: write() raises until a new driver is made. Safe to call again
    (close() does): "PWM already off" from lgpio is not an error. After a
    clean estop the driver sends b"s" on the heartbeat pipe (stopped).
"""

from __future__ import annotations

import math
import os
import signal
import sys

from hw.limits import MOTOR_MAX_DUTY, clamp

PWM_FREQ_HZ = 1000
MOTOR_PINS = ((12, 13), (18, 19))  # (A, B) for M1 (u_l), M2 (u_r)
MOTOR_SIGN = (-1, -1)  # pin command = sign * u; u > 0 = forward (M2, 2026-12-13)
ALL_PINS = tuple(p for pair in MOTOR_PINS for p in pair)
HEARTBEAT_ENV = "SUPERVISOR_HB_FD"  # set by src/control/supervisor.py


def heartbeat_fd_from_env() -> int | None:
    """The supervisor's heartbeat pipe, or None when not run under it."""
    v = os.environ.get(HEARTBEAT_ENV)
    if v is None:
        return None
    fd = int(v)
    os.set_blocking(fd, False)
    return fd


def exit_on_sigterm() -> None:
    """Turn SIGTERM into SystemExit so `finally` / `with` runs close() -> estop.
    (The default SIGTERM action ends the process without running them.)"""
    def _h(signum, frame):
        sys.exit(128 + signum)
    signal.signal(signal.SIGTERM, _h)


class NullDrive:
    """Limits and records commands like a real driver, but drives nothing."""

    def __init__(self):
        self.last = (0.0, 0.0)
        self.writes = 0
        self.clipped = 0

    def write(self, u_l: float, u_r: float) -> tuple[float, float]:
        if not (math.isfinite(u_l) and math.isfinite(u_r)):
            self.stop()
            raise ValueError(f"non-finite command: {u_l!r}, {u_r!r}")
        l, cl = clamp(u_l, -MOTOR_MAX_DUTY, MOTOR_MAX_DUTY, "u_l")
        r, cr = clamp(u_r, -MOTOR_MAX_DUTY, MOTOR_MAX_DUTY, "u_r")
        self.clipped += int(cl or cr)
        self.last = (l, r)
        self.writes += 1
        return self.last

    def stop(self) -> None:
        self.last = (0.0, 0.0)


class EstopLatched(RuntimeError):
    pass


class LgpioDrive:
    """Software-PWM driver for the MDD3A. `lg` is the lgpio module (or a fake)."""

    def __init__(self, lg=None, chip: int = 0, freq_hz: int = PWM_FREQ_HZ,
                 heartbeat_fd: int | None = None, sign: tuple[int, int] = MOTOR_SIGN):
        if lg is None:
            import lgpio as lg
        if any(x not in (1, -1) for x in sign) or len(sign) != 2:
            raise ValueError(f"sign must be two of +1/-1, got {sign!r}")
        self.lg = lg
        self.sign = tuple(sign)
        self.heartbeat_fd = heartbeat_fd  # one byte per write() to the supervisor
        self.freq = freq_hz
        self.last = (0.0, 0.0)
        self.writes = 0
        self.clipped = 0
        self.estopped = False
        self._duty = {}  # pin -> percent currently set
        self._closed = False
        self.h = lg.gpiochip_open(chip)
        try:
            for pin in ALL_PINS:
                lg.gpio_claim_output(self.h, pin, 0)
            for pin in ALL_PINS:
                self._pwm(pin, 0.0)
        except Exception:
            self._release()
            raise

    # -- low level ---------------------------------------------------------
    def _pwm(self, pin: int, percent: float) -> None:
        if self._duty.get(pin) == percent:
            return  # unchanged: restarting the PWM every tick would shift its phase
        self.lg.tx_pwm(self.h, pin, self.freq, percent)
        self._duty[pin] = percent

    def _hard_low(self, pin: int) -> None:
        self.lg.tx_pwm(self.h, pin, 0, 0)  # PWM off (does not write LOW by itself)
        self.lg.gpio_write(self.h, pin, 0)
        self._duty.pop(pin, None)

    def _set_motor(self, pins: tuple[int, int], u: float) -> None:
        a, b = pins
        on, off = (a, b) if u > 0 else (b, a)
        percent = abs(u) * 100.0
        if percent > 0 and self._duty.get(off, 0.0) > 0:
            self._hard_low(off)       # direction change: old side LOW first
            self._pwm(off, 0.0)
        elif percent == 0:
            self._pwm(off, 0.0)
        self._pwm(on, percent)

    # -- public ------------------------------------------------------------
    def write(self, u_l: float, u_r: float) -> tuple[float, float]:
        if self.estopped:
            raise EstopLatched("estop latched; make a new driver")
        if not (math.isfinite(u_l) and math.isfinite(u_r)):
            self.estop()
            raise ValueError(f"non-finite command: {u_l!r}, {u_r!r}")
        l, cl = clamp(u_l, -MOTOR_MAX_DUTY, MOTOR_MAX_DUTY, "u_l")
        r, cr = clamp(u_r, -MOTOR_MAX_DUTY, MOTOR_MAX_DUTY, "u_r")
        self.clipped += int(cl or cr)
        self._set_motor(MOTOR_PINS[0], self.sign[0] * l)
        self._set_motor(MOTOR_PINS[1], self.sign[1] * r)
        self.last = (l, r)  # in the u convention (u > 0 = forward), as logged
        self.writes += 1
        self._heartbeat()
        return self.last

    def _heartbeat(self) -> None:
        if self.heartbeat_fd is None:
            return
        try:
            os.write(self.heartbeat_fd, b"h")
        except BlockingIOError:
            pass  # pipe full: the supervisor is behind, the last bytes are enough
        except BrokenPipeError:
            # supervisor gone: nothing would set the pins LOW if we die -> stop now
            self.estop()
            raise

    def stop(self) -> None:
        """Normal stop: 0 % duty on every pin (applies at the next PWM cycle)."""
        if self.estopped:
            return
        for pin in ALL_PINS:
            self._pwm(pin, 0.0)
        self.last = (0.0, 0.0)

    def estop(self) -> None:
        """Emergency stop: PWM off then LOW on every pin. Latches."""
        self.estopped = True
        errors = []
        for pin in ALL_PINS:  # turn every PWM off before writing any LOW
            try:
                self.lg.tx_pwm(self.h, pin, 0, 0)
            except Exception as e:  # keep going: the other pins must still stop
                if not self._pwm_already_off(e):
                    errors.append(e)
        for pin in ALL_PINS:
            try:
                self.lg.gpio_write(self.h, pin, 0)
            except Exception as e:
                errors.append(e)
        self._duty.clear()
        self.last = (0.0, 0.0)
        if errors:
            raise RuntimeError(f"estop: {len(errors)} lgpio call(s) failed: {errors[0]!r}")
        self._tell_supervisor_stopped()

    def _tell_supervisor_stopped(self) -> None:
        """Pins are LOW: tell the supervisor so it does not kill a slow, clean exit."""
        if self.heartbeat_fd is None:
            return
        try:
            os.write(self.heartbeat_fd, b"s")
        except (BlockingIOError, BrokenPipeError):
            pass  # full: it will see the exit anyway; gone: nothing to tell

    def _pwm_already_off(self, e: Exception) -> bool:
        """lgpio returns LG_BAD_PWM_MICROS when PWM is turned off on a pin with
        no active PWM (lgTxPwm -> xSetAsPwm, lg master source; seen on 0.2.0.0
        at the second estop on 2026-12-12). That pin is already off."""
        code = getattr(self.lg, "BAD_PWM_MICROS", None)
        if code is None:
            return False
        # lgpio.error keeps the text in .value; its str() is repr(value), quoted
        return getattr(e, "value", None) == self.lg.error_text(code)

    def close(self) -> None:
        if self._closed:
            return
        try:
            self.estop()
        finally:
            self._release()

    def _release(self) -> None:
        self._closed = True
        for pin in ALL_PINS:
            try:
                self.lg.gpio_free(self.h, pin)
            except Exception:
                pass
        try:
            self.lg.gpiochip_close(self.h)
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False
