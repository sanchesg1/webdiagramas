# 🚀 DeliveryColón — Desplegar en Railway

## Paso 1 — Preparar el repositorio

Desde tu laptop:

```bash
cd ~/Documentos/peya-colon

# Copiar archivos de configuración al proyecto
# (estos archivos te los paso yo, copialos a la raíz del proyecto)
# - package.json (el de la raíz, no tocar los de cada subcarpeta)
# - railway.json
# - nixpacks.toml
# - .gitignore
```

## Paso 2 — Reemplazar server.js

Reemplazá `backend/server.js` con la nueva versión que te paso
(tiene soporte para servir los frontends en producción).

## Paso 3 — Reemplazar los 3 frontends

Reemplazá estos archivos con las nuevas versiones:
- `delivery-colon/src/App.jsx`
- `seller-panel/src/App.jsx`
- `rider-app/src/App.jsx`

(Tienen detección automática: en local usan puerto 3001, en producción usan la misma URL de Railway)

## Paso 4 — Probar el build local

```bash
cd ~/Documentos/peya-colon
npm run build:all
```

Esto:
1. Instala dependencias en las 4 carpetas
2. Compila los 3 frontends
3. Copia todo a `backend/public/`

Después probá:
```bash
cd backend
node server.js
```

Abrí `http://localhost:3001` → buyer
Abrí `http://localhost:3001/seller` → seller
Abrí `http://localhost:3001/rider` → rider

Si funciona, estamos listos para subir.

## Paso 5 — Crear repositorio en GitHub

```bash
cd ~/Documentos/peya-colon

git init
git add .
git commit -m "DeliveryColón v1"

# Crear repo en GitHub (desde github.com/new)
# Nombre: delivery-colon (o el que quieras)
# Privado o público

git remote add origin https://github.com/TU_USUARIO/delivery-colon.git
git branch -M main
git push -u origin main
```

## Paso 6 — Crear proyecto en Railway

1. Andá a **https://railway.com** y logueate con GitHub
2. Click **"New Project"**
3. Click **"Deploy from GitHub Repo"**
4. Seleccioná tu repo **delivery-colon**
5. Railway va a detectar el proyecto y empezar a compilar

## Paso 7 — Agregar volumen para la base de datos

⚠️ Esto es IMPORTANTE — sin volumen, la DB se borra cada deploy.

1. En el dashboard de Railway, hacé click en tu servicio
2. Click **"+ New"** → **"Volume"**
3. Mount Path: `/app/backend`
4. Esto hace que `delivery_colon.db` persista entre deploys

## Paso 8 — Generar dominio público

1. En tu servicio de Railway, andá a **Settings** → **Networking**
2. Click **"Generate Domain"**
3. Te da algo como: `delivery-colon-production.up.railway.app`

## Paso 9 — Probar

Abrí en el navegador:
- `https://TU-DOMINIO.up.railway.app` → Comprador
- `https://TU-DOMINIO.up.railway.app/seller` → Vendedor
- `https://TU-DOMINIO.up.railway.app/rider` → Repartidor

## Paso 10 — Recompilar APKs para producción

Ahora las APKs tienen que apuntar a Railway en vez de tu IP local:

```bash
cd ~/Documentos/peya-colon

# BUYER
cat > delivery-colon/capacitor.config.json << EOF
{
  "appId": "com.deliverycolon.buyer",
  "appName": "DeliveryColón",
  "webDir": "dist",
  "server": {
    "url": "https://TU-DOMINIO.up.railway.app"
  }
}
EOF

# SELLER
cat > seller-panel/capacitor.config.json << EOF
{
  "appId": "com.deliverycolon.seller",
  "appName": "DC Vendedor",
  "webDir": "dist",
  "server": {
    "url": "https://TU-DOMINIO.up.railway.app/seller"
  }
}
EOF

# RIDER
cat > rider-app/capacitor.config.json << EOF
{
  "appId": "com.deliverycolon.rider",
  "appName": "DC Repartidor",
  "webDir": "dist",
  "server": {
    "url": "https://TU-DOMINIO.up.railway.app/rider"
  }
}
EOF
```

Después recompilá:
```bash
for APP in delivery-colon seller-panel rider-app; do
  cd ~/Documentos/peya-colon/$APP
  npx vite build
  npx cap sync android
  cd android
  export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
  ./gradlew assembleDebug
  cd ~/Documentos/peya-colon
done

# Copiar APKs
cp delivery-colon/android/app/build/outputs/apk/debug/app-debug.apk apks/DeliveryColon.apk
cp seller-panel/android/app/build/outputs/apk/debug/app-debug.apk apks/DC-Vendedor.apk
cp rider-app/android/app/build/outputs/apk/debug/app-debug.apk apks/DC-Repartidor.apk
```

Ahora las APKs funcionan sin tu laptop encendida. 🎉

---

## Actualizar después de cambios

Cada vez que hagamos cambios al código:

```bash
cd ~/Documentos/peya-colon
git add .
git commit -m "descripción del cambio"
git push
```

Railway detecta el push y redeploya automáticamente en ~2 minutos.

## Costos estimados

Railway cobra por uso:
- **Starter plan**: $5/mes incluidos (créditos)
- Tu app va a usar ~$5-8/mes (backend liviano + SQLite)
- Volumen: $0.25/GB/mes (tu DB va a ser <100MB)

**Total estimado: ~$5-8 USD/mes**
