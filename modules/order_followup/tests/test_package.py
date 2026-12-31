import order_followup.chase
import order_followup.replies


def test_the_two_parts_exist() -> None:
    assert order_followup.chase.__doc__ and order_followup.replies.__doc__
