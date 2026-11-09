from django.shortcuts import render

def bienvenida(request):
    return render(request, 'principal/bienvenida.html')

def login_view(request):
    return render(request, 'principal/login.html')

def registro(request):
    return render(request, 'principal/registro.html')

def deteccion(request):
    return render(request, 'principal/deteccion.html')

def orientacion(request):
    return render(request, 'principal/orientacion.html')

def canalizacion(request):
    return render(request, 'principal/canalizacion.html')

def prevencion(request):
    return render(request, 'principal/prevencion.html')
