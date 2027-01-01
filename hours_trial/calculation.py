"""Return the number of billing units, rounding each entry up separately."""


def calculate(batch):
    unit = batch["quantum"]
    return {"units": sum((minutes + unit - 1) // unit for minutes in batch["minutes"])}
