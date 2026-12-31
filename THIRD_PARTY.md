# Field index provenance

DynaDiff uses field names, positions, widths and types from the [PyDyna project](https://github.com/ansys/pydyna/tree/b0b967920dbbd51b293315b8062df11b477ec835/codegen) at commit `b0b967920dbbd51b293315b8062df11b477ec835`. This project distributes its software under [MIT](LICENSE-PYDYNA). The copyright and permission notice is included in source and wheel distributions.

The inputs are `codegen/kwd.json` and the CONTACT records from `codegen/additional-cards.json`. Run `python tools/build_layouts.py /path/to/pydyna/codegen` from the DynaDiff root with an offline checkout of that revision. The generator keeps only the four structural properties, normalizes labels and shares identical field rows. No manual descriptions, examples, test models or solver binaries are bundled. No PyDyna installation is needed at runtime.

The index supplies layout hints. The parser does not implement PyDyna's full code generation, conditional cards, solver validation or release-specific defaults. DynaDiff is independent of the upstream authors. Input deck provenance is recorded separately in [examples](examples/README.md).
