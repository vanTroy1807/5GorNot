import time

from detector import (
    get_data_sub_id,
    resolve_phone_id,
    get_network_state,
)

from state_machine import (
    StateMachine,
    log,
    IDLE,
    PENDING_BLOCK,
)

machine = StateMachine()

data_sub_id = get_data_sub_id()
data_phone_id = resolve_phone_id(data_sub_id)

log(f"Monitoring data SIM on phoneId={data_phone_id}")

machine.initialize(
    get_network_state(data_phone_id)
)

while True:

    new_sub_id = get_data_sub_id()

    if new_sub_id != data_sub_id:

        data_sub_id = new_sub_id
        data_phone_id = resolve_phone_id(data_sub_id)

        log(
            f"Data SIM changed: "
            f"subId={data_sub_id} "
            f"phoneId={data_phone_id}"
        )

        machine.initialize(
            get_network_state(data_phone_id)
        )

        time.sleep(1)
        continue

    network = get_network_state(data_phone_id)

    machine.update(network)

    time.sleep(1)
