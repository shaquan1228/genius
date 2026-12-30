import Base
import ./types.bend as T
import ./GNS001.bend as GNS001

def bad() -> Empty:
  GNS001.theorem(T.AboutToAct{T.AttemptKey{1n, 1n}, 2n, False{}}, T.Start{}, Inl{{==}}, {==})
