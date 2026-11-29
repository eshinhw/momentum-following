import pandas as pd
from backtesting import Strategy
from backtesting.lib import crossover


def sma(values, n):
    return pd.Series(values).rolling(n).mean()


class SmaCrossover(Strategy):
    fast_period = 20
    slow_period = 50

    def init(self):
        close = self.data.Close
        self.fast_sma = self.I(sma, close, self.fast_period)
        self.slow_sma = self.I(sma, close, self.slow_period)

    def next(self):
        if crossover(self.fast_sma, self.slow_sma):
            self.buy()
        elif crossover(self.slow_sma, self.fast_sma):
            self.position.close()
