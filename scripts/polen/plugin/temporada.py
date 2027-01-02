# Datos como si hoy fuera HOY: recorta los archivos y rehace las fichas en el clon (luego git checkout)
import os,sys
sys.path.insert(0,'/home/claude/repo/scripts/polen')
import redes, ciudades
H=os.environ['HOY']; L=redes.leer
redes.leer=lambda r:{k:v for k,v in L(r).items() if k[0]<H}
ciudades.main()
