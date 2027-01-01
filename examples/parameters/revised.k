$ Original MIT DynaDiff synthetic parameter demo.
*KEYWORD
*PARAMETER
Rgauge,1.0,Rfactor,1.1,Rforce,240,Icurve,80
*PARAMETER_EXPRESSION
Rthick,&gauge*factor
Ryield,force+25
*INCLUDE
patch.k
*END
