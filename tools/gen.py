"""Generates the C test hooks (parameters.c) for a routine from its Spec."""
from .spec import FLAGS, SpecError


def resolve(location, symbols):
    """Turn a location into a register name or an address."""
    if isinstance(location, tuple):
        label, offset = location
        if label not in symbols:
            raise SpecError(f"label '{label}' is not defined in the source")
        return symbols[label] + offset
    return location


def lvalue(location, symbols):
    location = resolve(location, symbols)
    if isinstance(location, str):
        return f"threadContext->machine.state.{location.lower()}"
    return f"memory[0x{location:04x}]"


def mask(bits):
    return f"UINT64_C(0x{(1 << bits) - 1:x})"


def generate(spec, symbols):
    """Return the text of parameters.c for a declarative (non custom) spec."""
    lines = []
    emit = lines.append
    emit(f"// Generated from the header of {spec.path.name} - do not edit.")
    emit(f"// {spec.raw['op']}")
    emit("")
    emit("static const uint64_t INPUT_START = 0;")
    emit(f"static const uint64_t INPUT_END   = UINT64_C(1) << {spec.x_bits + spec.y_bits};")
    emit("")
    emit("static inline void get_operands(uint64_t input, uint64_t *x, uint64_t *y) {")
    emit(f"    *x = input & {mask(spec.x_bits)};")
    emit(f"    *y = (input >> {spec.x_bits}) & {mask(spec.y_bits)};")
    emit("}")
    emit("")
    emit("void test_pre(thread_context_t* threadContext, uint64_t input) {")
    emit("    zuint8* memory = threadContext->machine.context;")
    emit("    uint64_t x, y;")
    emit("    (void) memory;")
    emit("    get_operands(input, &x, &y);")
    for target, value in spec.pokes:
        if target == "P":
            emit(f"    threadContext->machine.state.p = 0x{value & 0xff:02x};")
        elif isinstance(target, str) and target in FLAGS and target not in ("A", "X", "Y"):
            if value:
                emit(f"    threadContext->machine.state.p |= 0x{FLAGS[target]:02x};")
            else:
                emit(f"    threadContext->machine.state.p &= (zuint8) ~0x{FLAGS[target]:02x};")
        else:
            emit(f"    {lvalue(target, symbols)} = 0x{value & 0xff:02x};")
    for name, locations in (("x", spec.x), ("y", spec.y)):
        for index, location in enumerate(locations):
            emit(f"    {lvalue(location, symbols)} = (zuint8) ({name} >> {8 * index});")
    emit("}")
    emit("")
    emit("uint64_t test_post(thread_context_t* threadContext) {")
    emit("    zuint8* memory = threadContext->machine.context;")
    emit("    (void) memory;")
    terms = [f"((uint64_t) {lvalue(location, symbols)} << {8 * index})" for index, location in enumerate(spec.out)]
    emit("    return " + "\n         | ".join(terms) + ";")
    emit("}")
    emit("")
    emit("int is_correct(thread_context_t* threadContext, uint64_t input, uint64_t actual_result, uint64_t* expected) {")
    emit("    uint64_t x, y;")
    emit("    (void) threadContext;")
    emit("    get_operands(input, &x, &y);")
    if spec.signed:
        emit(f"    int64_t sx = (int64_t) (x << {64 - spec.x_bits}) >> {64 - spec.x_bits};    // sign extend")
        emit(f"    int64_t sy = (int64_t) (y << {64 - spec.y_bits}) >> {64 - spec.y_bits};")
        product = "(uint64_t) ((sx * sy)" + (f" >> {spec.shift})" if spec.shift else ")")
    else:
        product = "((x * y)" + (f" >> {spec.shift})" if spec.shift else ")")
    if spec.out_bits < 64:
        emit(f"    *expected = {product} & {mask(spec.out_bits)};")
    else:
        emit(f"    *expected = {product};")
    emit("    return actual_result == *expected;")
    emit("}")
    emit("")
    emit("void test_cleanup(void) {}")
    emit("")
    return "\n".join(lines)
