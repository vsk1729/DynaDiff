$ Original MIT patch. Illustrative inputs in tonne, mm, s.
*PARAMETER_EXPRESSION_LOCAL
Rpeak,force*2
*NODE
1,0,0,0
2,10,0,0
3,10,10,0
4,0,10,0
*ELEMENT_SHELL
101,10,1,2,3,4
*PART
Test rail
10,20,30
*SECTION_SHELL
20,2
&thick,&thick,&thick,&thick
*MAT_024
30,8e-9,180000,0.3,&yield
*DEFINE_CURVE
&curve
0,0
0.01,&peak
0.02,<force/2>
*LOAD_NODE_POINT
3,1,&curve,-1
