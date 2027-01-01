$ Original MIT DynaDiff review example. Invented inputs in tonne, mm, s.
*NODE
1,0,0,0
2,10,0,0
3,10,5,0
4,0,5,0
5,15,0,0
6,25,0,0
9,0,0,2
10,10,0,2
11,10,5,2
12,0,5,2
*PART
Outer rail
10,1,30
*PART
Bracket
20,1,30
*PART
Inner rail
40,2,30
*SECTION_SHELL
2,2
1,1,1,1
*ELEMENT_SHELL
101,10,1,2,3,4
102,20,5,6,7,8
103,40,9,10,11,12
*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID
50,Assembly to inner rail
90,40,2,3
0.18,0.12
1,1
