import requests


class WeatherService:

    def clima_actual(self, ciudad="Ciudad de México"):

        try:

            url = (
                "https://wttr.in/"
                + ciudad
                + "?format=j1"
            )

            respuesta = requests.get(
                url,
                timeout=5
            )

            datos = respuesta.json()

            actual = datos["current_condition"][0]

            temperatura = int(
                actual["temp_C"]
            )

            sensacion = int(
                actual["FeelsLikeC"]
            )

            lluvia = float(
                actual["precipMM"]
            )

            descripcion = actual["weatherDesc"][0]["value"]


            mensaje = (
                f"El clima actual en {ciudad} es "
                f"{descripcion}, "
                f"con {temperatura} grados. "
            )


            if sensacion <= 15:
                mensaje += (
                    "La sensación es fresca, "
                    "te recomiendo llevar chamarra. "
                )

            elif temperatura >= 28:
                mensaje += (
                    "Hace calor, mantente hidratado. "
                )


            if lluvia > 0:
                mensaje += (
                    "Parece que puede llover, "
                    "considera llevar paraguas. "
                )

            else:
                mensaje += (
                    "No parece que vaya a llover por ahora. "
                )


            return mensaje


        except Exception:

            return (
                "No pude consultar el clima. "
            )

    def resumen_noche(self, ciudad):
        """Lectura actual sin confundir precipitación observada con pronóstico."""
        try:
            r = requests.get("https://wttr.in/" + requests.utils.quote(ciudad, safe=""),
                             params={"format":"j1", "lang":"es"}, timeout=6)
            r.raise_for_status()
            datos = r.json()["current_condition"][0]
            grados = round(float(datos["temp_C"]))
            lluvia = float(datos["precipMM"]) > 0
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError):
            if ciudad.casefold() not in {"ciudad de méxico", "ciudad de mexico", "cdmx", "mexico city"}:
                raise
            r = requests.get("https://api.open-meteo.com/v1/forecast",
                             params={"latitude":19.43, "longitude":-99.13,
                                     "current":"temperature_2m,precipitation"}, timeout=6)
            r.raise_for_status()
            datos = r.json()["current"]
            grados = round(datos["temperature_2m"])
            lluvia = datos["precipitation"] > 0
        return f"Ahora en {ciudad} hay {grados} grados" + (", con lluvia." if lluvia else ", sin lluvia.")
