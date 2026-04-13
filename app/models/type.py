from typing import Literal, TypedDict


RegishtersType = Literal['holding_registers', 'coils', 'input_registers', 'discrete_inputs']

WriteMethod = Literal['write_registers', 'write_coils', 'write_input_registers', 'write_discrete_inputs']

ReadMethod = Literal['read_holding_registers', 'read_input_registers', 'read_discrete_inputs', 'read_coils']

class AddressConfig(TypedDict):
    index: int
    data_type: RegishtersType

class AddressItem(TypedDict):
    address: int
    data_type: RegishtersType
    key: str
    description: str | None
    decimal_places: int

class MergeConfig(TypedDict):
    start: int
    count: int
    slave: int
    method: ReadMethod | WriteMethod
