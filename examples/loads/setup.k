$ Original MIT comparison fixture. Invented nodes and loading definitions.
*NODE
1,0,0,0
2,0,10,0
3,10,10,0
4,10,0,0
*BOUNDARY_SPC_SET
40,0,1,1,1,0,0,0
*LOAD_NODE_SET
40,2,80,2
*BOUNDARY_PRESCRIBED_MOTION_NODE
4,1,0,80,-1
