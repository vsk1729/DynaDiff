# Crash deck comparison guide

Start with `dynadiff --list-keywords` for the complete installed catalog. Prefix filtering is case insensitive. For example, `dynadiff --list-keywords MAT_ADD` lists material extensions. The inventory has 31 core names including framing and include directives, 3,568 indexed names and 22 presence-only CONTROL flags. It excludes suffix combinations synthesized while parsing, such as many contact ID variants.

## Engineering review checklist

| Area | Examples | Matching and interpretation |
| --- | --- | --- |
| Impact setup | INITIAL_VELOCITY_NODE, INITIAL_VELOCITY_RIGID_BODY, INITIAL_VELOCITY_GENERATION | NID, PID or target ID. Review velocity components, scale and coordinate system together. |
| Supports | BOUNDARY_SPC_NODE, BOUNDARY_SPC_SET, BOUNDARY_PRESCRIBED_MOTION_NODE, SET and RIGID variants | Compare restraint flags by target, prescribed motion by target/DOF where possible. Check LCID and then the curve diff. |
| Loads | LOAD_NODE_POINT, LOAD_NODE_SET, LOAD_RIGID_BODY, LOAD_BODY_X/Y/Z, LOAD_SEGMENT_SET | Target/DOF for point, set and rigid loads. Unnumbered body load blocks follow occurrence order. |
| Contact | CONTACT_AUTOMATIC_SINGLE_SURFACE, AUTOMATIC_SURFACE_TO_SURFACE, AUTOMATIC_NODES_TO_SURFACE, TIED and TIEBREAK variants | Use the ID suffix to match CID and heading. Anonymous interfaces follow occurrence order. Common three-row interfaces support optional A–G rows in order. Tiebreak and mortar use their own layout hints. |
| Impact barriers | RIGIDWALL_PLANAR, RIGIDWALL_PLANAR_MOVING, RIGIDWALL_GEOMETRIC variants | Numbered walls use an ID line. Compare normals, friction and speed in the supplied frame. |
| Connections | CONSTRAINED_NODAL_RIGID_BODY, EXTRA_NODES, RIGID_BODIES, JOINT and SPOTWELD families | Rigid links by ID pair, extra nodes by part and node or set, standard CNRBs by PID. See README for weld rules. |
| Mesh and added mass | NODE, ELEMENT_SHELL, ELEMENT_SHELL_THICKNESS, ELEMENT_BEAM, ELEMENT_SOLID, ELEMENT_MASS, ELEMENT_DISCRETE | Compare explicit coordinates, connectivity, thicknesses and mass fields by ID. Use `--mass-units` for initial geometric mass, CG and inertia estimates on supported records. Review exclusions in the mass report. |
| Materials | MAT_001, 003, 020, 024, 034, 057, 063, 083, 100, 123, 126, 187, 258, 280 | Numeric and descriptive names are included. Selected equivalent aliases share a kind. Other name changes can appear as removal plus addition. |
| Failure | MAT_ADD_EROSION, MAT_ADD_DAMAGE_GISSMO | Compare explicit damage inputs separately from base material and referenced curves. No evaluation of damage evolution. |
| Occupant systems | MAT_SEATBELT, ELEMENT_SEATBELT, RETRACTOR, SLIPRING, SENSOR, PRETENSIONER, AIRBAG and SENSOR families | Use `--restraints` for linked inputs and `--dummy-set NSID` for selected landmark motion. Review positional labels for type-dependent sensors and optional inflator cards. |
| Stamping history | INITIAL_STRESS_SHELL, INITIAL_STRAIN_SHELL, INITIAL_STRESS_SOLID, INITIAL_STRAIN_SOLID | Ordinary short rows by EID and integration-point index. Give explicit shell integration counts. Extended tensor or history formats fall back to text. |
| Solution controls | CONTROL_TIMESTEP, TERMINATION, CONTACT, HOURGLASS, ENERGY, SHELL, BULK_VISCOSITY, MPP | Compare fields such as TSSFAC and DT2MS. Repeated control blocks match in input order. Presence flags detect added and removed header-only options. |
| Channels | DATABASE_BINARY_D3PLOT, EXTENT_BINARY, GLSTAT, RCFORC, SLEOUT, HISTORY and CROSS_SECTION | Compare intervals, flags and channel requests. Supported history lists use membership. Cross sections with the ID suffix match by ID. |
| Definitions | SET_NODE_LIST, PART_LIST, SHELL_LIST, SOLID, BEAM, DISCRETE, SEGMENT, DEFINE_CURVE, TABLE, BOX, VECTOR, COORDINATE | Compare memberships, ranges, ordered curve points and explicit definition fields. |
| Parameters | PARAMETER and PARAMETER_EXPRESSION with LOCAL, MUTABLE or NOECHO | Default comparison retains symbolic input. Use `--parameters` to resolve the numeric subset described in the [README](README.md). |

## How to interpret the report

- **Check the include tree first.** Ordinary INCLUDE resolves against the including folder, top deck folder, then previously supplied search paths. INCLUDE_PATH is rooted at the deck folder and INCLUDE_PATH_RELATIVE at the including file. All paths must remain inside the top deck folder. Missing files and cycles fail. INCLUDE_TRANSFORM and other unsupported include directives are compared as text only. Their referenced files are not traversed. File moves alone appear in the tree, not as changes to entities.
- **Read the matching mode.** Layout metadata describes field positions, not complete keyword grammars. Index coverage varies by option and LS-DYNA release. Unknown blocks and ambiguous extra rows remain visible through text comparison, after stripping comments and trailing whitespace. Invalid core inputs may fail outright. Repeated keys on extended records are paired by their ordinal within that key. Core duplicate IDs fail. Inserting a block can shift later anonymous matches.
- **Review lists carefully.** Explicit lists and ordinary history ID requests ignore ordering and zero padding but preserve duplicate counts. A modified list reports removed values on the baseline side and additions on the candidate side. Segment rows retain node order. GENERATE ranges stay as ranges, without expansion. A change from an explicit list to a generated range is reported structurally. Order-sensitive applications should also review the original lists.
- **Use compatible formats.** Use UTF-8 short fixed-width or comma-separated decks in identical units. D and compact exponents are supported for real fields. The tolerance applies only to each NODE coordinate. Include all placeholder rows required by your option. Reserved areas, blank lines, omitted optional rows and mixed formats can affect alignment. Long format, I10 options, encrypted decks, full solver expression semantics and transformed entity IDs are outside the validated scope.
- **Review the source before accepting results.** DynaDiff does not resolve solver defaults or follow all references, match renumbered meshes geometrically, check load-case validity, or estimate changes to physical response. No difference means no difference detected in the compared representation. It does not establish equivalent crash behavior.

## Verification

Run `python -m unittest discover -s tests -v`. Tests include individual engineering edits, multi-record reordering, unknown keywords, malformed inputs, provenance and artificial probes of layout dispatch. Artificial probes exercise the parser and do not constitute valid solver decks. No commercial solver or OEM deck is required. See [metadata attribution](THIRD_PARTY.md) and [fixture provenance](examples/README.md).
