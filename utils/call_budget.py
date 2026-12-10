class CallBudget:

    def __init__(self, max_calls):

        if max_calls < 1:
            raise ValueError("max_calls must be positive")

        self.max_calls = max_calls
        self.calls = 0

    def consume(self):

        if self.calls >= self.max_calls:
            raise RuntimeError("API call limit reached")

        self.calls += 1

    @property
    def remaining(self):
        return self.max_calls - self.calls