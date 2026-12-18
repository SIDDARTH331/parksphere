"""Single owner of the GPIO pins for the supervised miniature parking model."""
import time
import config


class PrototypeGPIO:
    def __init__(self, gpio):
        self.gpio = gpio
        self.pwms = {}
        gpio.setmode(gpio.BCM)
        try:
            for trig, echo in config.SENSOR_PINS.values():
                gpio.setup(trig, gpio.OUT, initial=gpio.LOW)
                gpio.setup(echo, gpio.IN, pull_up_down=gpio.PUD_DOWN)
            for kind, pin in config.SERVO_PINS.items():
                gpio.setup(pin, gpio.OUT, initial=gpio.LOW)
                pwm = gpio.PWM(pin, 50)
                self.pwms[kind] = pwm
                pwm.start(0)
        except Exception:
            self.close()
            raise

    def distance(self, slot):
        gpio = self.gpio
        trig, echo = config.SENSOR_PINS[slot]
        if gpio.input(echo):
            return None
        gpio.output(trig, gpio.LOW)
        time.sleep(0.000002)
        gpio.output(trig, gpio.HIGH)
        time.sleep(0.00001)
        gpio.output(trig, gpio.LOW)

        deadline = time.monotonic() + 0.04
        while not gpio.input(echo):
            if time.monotonic() >= deadline:
                return None
        start = time.monotonic()
        while gpio.input(echo):
            if time.monotonic() >= deadline:
                return None
        distance = (time.monotonic() - start) * 17150
        if not config.SENSOR_MIN_DISTANCE_CM <= distance <= config.SENSOR_MAX_DISTANCE_CM:
            return None
        return round(distance, 2)

    def read_all(self, stop):
        readings = {}
        for slot in config.MONITORED_SLOTS:
            if stop.is_set():
                break
            readings[slot] = self.distance(slot)
            # Avoid cross-talk: never trigger two ultrasonic modules together.
            stop.wait(0.06)
        return readings

    def move(self, kind, duty):
        pwm = self.pwms[kind]
        pwm.ChangeDutyCycle(duty)
        try:
            time.sleep(0.45)
        finally:
            pwm.ChangeDutyCycle(0)

    def close(self):
        # Do not command movement automatically on shutdown.
        for pwm in self.pwms.values():
            pwm.stop()
        self.gpio.cleanup()
