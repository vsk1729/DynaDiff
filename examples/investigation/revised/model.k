$ Original MIT DynaDiff comparison only. Invented data.
*KEYWORD
*PART
Crush block
10,1,30
*PART
Support plate
20,2,40
*SECTION_SOLID
1,1
*SECTION_SHELL
2,2
1.4,2,2,2
*MAT_024
30,8e-9,170000,0.3,300
*MAT_024
40,8e-9,185000,0.3,300
$ Original MIT synthetic comparison fragments. Dimensions in deck units.
*NODE
1,0,0,0
2,2,0,0
3,2,2,0
4,0,2,0
5,0,0,2
6,2,0,2
8,0,2,2
7,2,2,-0.5
*ELEMENT_SOLID
101,10,1,2,3,4,5,6,7,8
*ELEMENT_SHELL
201,20,1,2,3,4
*END
