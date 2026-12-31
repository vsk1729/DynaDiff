$ Original partial mesh and material definitions for testing.
*NODE
1,0,0,0
2,25,0,0
3,25,25,0
4,0,25,0
*ELEMENT_SHELL
101,10,1,2,3,4
*PART
Rail coupon
10,20,30
*SECTION_SHELL
20,2
1.2,1.2,1.2,1.2
*MAT_024
30,7.85E-9,210000,0.3,350,1000
*DEFINE_CURVE
90
0,0.24
0.5,0.16
