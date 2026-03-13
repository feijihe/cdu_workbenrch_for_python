import datetime
import time
import threading
import logging
from dataclasses import dataclass, field
from enum import IntEnum
from app.models.MBServerApp.address import (
    TIME_YEAR_ADDRESS,
    TIME_MONTH_ADDRESS,
    TIME_DAY_ADDRESS,
    TIME_HOUR_ADDRESS,
    TIME_MINUTE_ADDRESS,
    TIME_SECOND_ADDRESS
)
from .Emiter import emiter

# logging setup(use INFO level,have warning and error)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# enumeration for time zones
class TimerZone(IntEnum):
    UTC_MINUS_12 = -12
    UTC_MINUS_11 = -11
    UTC_MINUS_10 = -10
    UTC_MINUS_9 = -9
    UTC_MINUS_8 = -8
    UTC_MINUS_7 = -7
    UTC_MINUS_6 = -6
    UTC_MINUS_5 = -5
    UTC_MINUS_4 = -4
    UTC_MINUS_3 = -3
    UTC_MINUS_2 = -2
    UTC_MINUS_1 = -1
    UTC = 0
    UTC_PLUS_1 = 1
    UTC_PLUS_2 = 2
    UTC_PLUS_3 = 3
    UTC_PLUS_4 = 4
    UTC_PLUS_5 = 5
    UTC_PLUS_6 = 6
    UTC_PLUS_7 = 7
    UTC_PLUS_8 = 8
    UTC_PLUS_9 = 9
    UTC_PLUS_10 = 10
    UTC_PLUS_11 = 11
    UTC_PLUS_12 = 12

def get_time_fields(target_time: datetime.datetime | None = None) -> list[int]:
    if target_time is None:
        target_time = datetime.datetime.now()
    return [
        target_time.year,
        target_time.month,
        target_time.day,
        target_time.hour,
        target_time.minute,
        target_time.second
    ]

time_address_list = [
    TIME_YEAR_ADDRESS,
    TIME_MONTH_ADDRESS,
    TIME_DAY_ADDRESS,
    TIME_HOUR_ADDRESS,
    TIME_MINUTE_ADDRESS,
    TIME_SECOND_ADDRESS
]

# dataclass for register bank(6 registers for Y,M,D,H,M,S)
@dataclass
class RegisterBank:
    registers: dict[int, int] = field(default_factory=lambda: {i: 0 for i in time_address_list})

    def read(self, address: int) -> int:
        return self.registers.get(address, 0)

    def write(self, address: int, value: int):
        if address in time_address_list:
            if value != self.registers[address]:
                self.registers[address] = value
                emiter.emit("on_time_update", address, value)
        else:
            logger.warning(f"Attempted to write to invalid register address: {address}")

    def read_all(self) -> dict[int, int]:
        return self.registers.copy()

    def write_all(self, values: dict[int, int]):
        for address, value in values.items():
            self.write(address, value)

class TimeZoneClock:
    timezone: TimerZone
    registers: RegisterBank
    _running: bool
    _lock: threading.Lock
    _thread: threading.Thread | None
    def __init__(self, initial_timezone: TimerZone = TimerZone.UTC):
        self.timezone = initial_timezone
        self.registers = RegisterBank()
        self._running = False
        self._lock = threading.Lock()
        self._thread = None
        
    def _update_from_system_time(self):
        utc_now = datetime.datetime.now(datetime.timezone.utc)
        target_time = utc_now + datetime.timedelta(hours=self.timezone.value)
        self._update_registers(target_time)
        logger.info(f"Initialized clock with timezone {self.timezone.value:+d}")

    def set_datetime(self, year: int, month: int, day: int, hour: int, minute: int, second: int):
        dt = datetime.datetime(year, month, day, hour, minute, second)
        self._update_registers(dt)
        logger.info(f"Set datetime to {year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}")
        
    def set_timezone(self, timezone: TimerZone):
        old_timezone = self.timezone
        self.timezone = timezone
        dt = self._get_registers_dt()
        dt += datetime.timedelta(hours=timezone.value - old_timezone.value)
        self._update_registers(dt)
        logger.info(f"Timezone changed to {timezone.value:+d}")

    def get_datetime(self) -> datetime.datetime:
        return self._get_registers_dt()
        
    def get_formatted_time(self) -> str:
        dt = self.get_datetime()
        
        return dt.strftime(f"%Y-%m-%d %H:%M:%S")
        
    def update_time(self):
        dt = self._get_registers_dt()

        dt += datetime.timedelta(seconds=1)  #add 1s

        self._update_registers(dt)
        
    def _update_registers(self, dt: datetime.datetime | None = None):
        with self._lock:
            if dt is None:
                dt = self.get_datetime()
            time_fields = get_time_fields(dt)
            for i, field in enumerate(time_fields, start=time_address_list[0]):
                self.registers.write(i, field)
    
    def _get_registers_dt(self) -> datetime.datetime:
        with self._lock:
            return datetime.datetime(
                    self.registers.read(time_address_list[0]),
                    self.registers.read(time_address_list[1]),
                    self.registers.read(time_address_list[2]),
                    self.registers.read(time_address_list[3]),
                    self.registers.read(time_address_list[4]),
                    self.registers.read(time_address_list[5])
                )
        

    def _clock_loop(self):
        while self._running:
            self.update_time()

            # current_second = self.registers.read(6) 
            # if current_second % 1 == 0:
            #     logger.info(f"Current time: {self.get_formatted_time()}")

            time.sleep(1)

    def start(self):
        self._update_from_system_time()
        if not self._running:
            self._running = True
            self._thread = threading.Thread(target=self._clock_loop, daemon=True)
            self._thread.daemon = True
            self._thread.start()
            logger.info("Clock started")

    def stop(self):
        self._running = False
        if hasattr(self, '_thread') and self._thread is not None:
            self._thread.join(timeout = 2)  #wait max 2s
        logger.info("Clock stopped")
        
    def get_registers(self) -> dict[int, int]:
        return self.registers.read_all()

    def set_registers(self, addresses: int, value: int):
        self.registers.write(addresses, value)
        logger.info(f"Register {addresses} set to {value}")
        if all(self.registers.read(i) != 0 for i in range(1,7)):
            logger.info("All time registers set, updating internal time.")

clock = TimeZoneClock(TimerZone.UTC_PLUS_8)

# code for testing
if __name__ == "__main__":
    clock = TimeZoneClock(TimerZone.UTC_PLUS_8)
    print("Initial time:", clock.get_formatted_time())
    
    clock.set_datetime(2004, 2, 12, 15, 30, 0)
    print("After set:", clock.get_formatted_time())
    
    clock.set_timezone(TimerZone.UTC_PLUS_9)
    print("After timezone change:", clock.get_formatted_time())
    
    clock.start()
    # time.sleep(5)  #see 5 seconds of updates
    # clock.stop()