"""Small .pex reader and interpreter: runs the compiled script outside the game."""
import struct


class Pex:
    """Functions and variables of a compiled script without properties."""

    ARGUMENTS = {0: 0, 10: 2, 11: 2, 12: 2, 13: 2, 14: 2, 20: 1, 21: 2, 22: 2, 24: 2, 26: 1, 30: 2, 31: 2, 34: 4, 35: 4}
    """Argument count of each opcode that does not take 3."""
    CALLS = (23, 24, 25)
    """Opcodes followed by a variable argument list."""

    def __init__(self, path):
        with open(path, 'rb') as file:
            self.data = file.read()
        self.pos = 0
        self._read('IBBHQ')
        for _ in range(3):
            self._text()
        self.strings = [self._text() for _ in range(self._read('H'))]
        self._skip_debug_info()
        for _ in range(self._read('H')):
            self._read('HB')
        self.functions, self.variables = {}, {}
        for _ in range(self._read('H')):
            self._object()
        assert self.pos == len(self.data)

    def _read(self, layout):
        """Big-endian values; a single one comes unwrapped."""
        values = struct.unpack_from('>' + layout, self.data, self.pos)
        self.pos += struct.calcsize('>' + layout)
        return values[0] if len(values) == 1 else values

    def _text(self):
        size = self._read('H')
        self.pos += size
        return self.data[self.pos - size:self.pos].decode('latin1')

    def _name(self):
        return self.strings[self._read('H')].lower()

    def _skip_debug_info(self):
        if self._read('B'):
            self._read('Q')
            for _ in range(self._read('H')):
                self._read('HHHB')
                lines = self._read('H')
                self.pos += 2 * lines

    def _object(self):
        self._read('HIHHIH')
        for _ in range(self._read('H')):
            name = self._name()
            self._read('HI')
            self.variables[name] = self._value()[1]
        assert self._read('H') == 0, 'properties are not supported'
        for _ in range(self._read('H')):
            self._read('H')
            for _ in range(self._read('H')):
                name = self._name()
                self.functions[name] = self._function()

    def _value(self):
        """('id', name) or ('const', value)."""
        kind = self._read('B')
        if kind == 0:
            return 'const', None
        if kind == 1:
            return 'id', self._name()
        if kind == 2:
            return 'const', self.strings[self._read('H')]
        return 'const', self._read({3: 'i', 4: 'f', 5: '?'}[kind])

    def _function(self):
        """(return type, parameters, locals, code)."""
        returns = self._name()
        self._read('HIB')
        parameters, local = [[(self._name(), self._name()) for _ in range(self._read('H'))] for _ in range(2)]
        code = []
        for _ in range(self._read('H')):
            opcode = self._read('B')
            arguments = [self._value() for _ in range(self.ARGUMENTS.get(opcode, 3))]
            if opcode in self.CALLS:
                arguments += [self._value() for _ in range(self._value()[1])]
            code.append((opcode, arguments))
        return returns, parameters, local, code


class Machine:
    """Runs a Pex against Python stand-ins for the game: `natives` holds global and self functions."""

    DEFAULTS = {'int': 0, 'float': 0.0, 'bool': False, 'string': ''}
    BINARY = {1: lambda a, b: a + b, 2: lambda a, b: a + b, 3: lambda a, b: a - b, 4: lambda a, b: a - b,
              5: lambda a, b: a * b, 6: lambda a, b: a * b, 9: lambda a, b: a % b, 16: lambda a, b: a < b,
              17: lambda a, b: a <= b, 18: lambda a, b: a > b, 19: lambda a, b: a >= b, 27: lambda a, b: a + b,
              32: lambda a, b: a[b], 15: lambda a, b: a == b if isinstance(a, (int, float, str)) else a is b}
    STEP_LIMIT = 5_000_000

    def __init__(self, pex, natives):
        self.pex, self.natives, self.globals, self.steps = pex, natives, dict(pex.variables), 0

    @classmethod
    def cast(cls, value, kind):
        """Papyrus cast; an object that is not of the kind becomes None."""
        if kind == 'string':
            return '' if value is None else str(value)
        if kind in cls.DEFAULTS:
            return {'int': int, 'float': float, 'bool': bool}[kind](value or 0)
        return value if kind in getattr(value, 'kinds', ()) else None

    def call(self, name, *arguments):
        """Calls a function of the script."""
        returns, parameters, local, code = self.pex.functions[name.lower()]
        values = {'self': self, **{n: self.DEFAULTS.get(t) for n, t in local}}
        values.update({n: a for (n, _), a in zip(parameters, arguments)})
        types = dict(parameters + local)

        def get(operand):
            kind, value = operand
            if kind == 'const':
                return value
            return values[value] if value in values else self.globals[value]

        def put(operand, value):
            target = operand[1]
            if target != '::nonevar':
                (values if target in values else self.globals)[target] = value

        at = 0
        while at < len(code):
            self.steps += 1
            assert self.steps < self.STEP_LIMIT
            opcode, args = code[at]
            jump = 1
            if opcode in self.BINARY:
                put(args[0], self.BINARY[opcode](get(args[1]), get(args[2])))
            elif opcode == 10:
                put(args[0], not get(args[1]))
            elif opcode in (11, 12):
                put(args[0], -get(args[1]))
            elif opcode == 13:
                put(args[0], get(args[1]))
            elif opcode == 14:
                put(args[0], self.cast(get(args[1]), types.get(args[0][1], '')))
            elif opcode == 20:
                jump = args[0][1]
            elif opcode in (21, 22):
                jump = args[1][1] if bool(get(args[0])) == (opcode == 21) else 1
            elif opcode == 23:
                put(args[2], self._method(get(args[1]), args[0][1], [get(a) for a in args[3:]]))
            elif opcode == 25:
                put(args[2], self.natives[args[0][1]][args[1][1]](*[get(a) for a in args[3:]]))
            elif opcode == 26:
                return get(args[0])
            elif opcode == 31:
                put(args[0], len(get(args[1])))
            elif opcode != 0:
                raise NotImplementedError(f'opcode {opcode}')
            at += jump
        return self.DEFAULTS.get(returns)

    def _method(self, target, name, arguments):
        if target is not self:
            assert target is not None, f'{name} called on None'
            return getattr(target, name)(*arguments)
        return self.call(name, *arguments) if name in self.pex.functions else self.natives['self'][name](*arguments)
