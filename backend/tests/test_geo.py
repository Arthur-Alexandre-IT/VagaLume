from app.services import geo


class TestResolveCity:
    def test_resolves_simple_name(self):
        city = geo.resolve_city("Curitiba")
        assert city is not None
        assert city.uf == "PR"

    def test_accent_and_case_insensitive(self):
        assert geo.resolve_city("sao paulo").name == "São Paulo"
        assert geo.resolve_city("FLORIANOPOLIS").uf == "SC"

    def test_disambiguates_with_uf(self):
        # "Bom Jesus" existe em vários estados
        assert geo.resolve_city("Bom Jesus, RS").uf == "RS"
        assert geo.resolve_city("Bom Jesus, PI").uf == "PI"

    def test_capital_wins_on_ambiguity(self):
        # Há mais de um "Rio Branco" (AC capital, MT); sem UF, capital ganha
        assert geo.resolve_city("Rio Branco").uf == "AC"

    def test_unknown_city_returns_none(self):
        assert geo.resolve_city("Cidade Inexistente Xyz") is None
        assert geo.resolve_city("Berlin") is None


class TestCitiesWithinRadius:
    def test_curitiba_20km_includes_metro_region(self):
        cities = geo.cities_within_radius("Curitiba", 20)
        assert cities is not None
        for expected in ("Curitiba", "São José dos Pinhais", "Pinhais", "Colombo"):
            assert expected in cities, f"{expected} deveria estar no raio de 20km"

    def test_curitiba_30km_reaches_araucaria(self):
        # Distância entre os centros dos municípios: Araucária ≈ 23 km
        assert "Araucária" in geo.cities_within_radius("Curitiba", 30)

    def test_radius_excludes_distant_cities(self):
        cities = geo.cities_within_radius("Curitiba", 20)
        assert "Ponta Grossa" not in cities  # ~100 km
        assert "Joinville" not in cities  # ~115 km

    def test_center_is_closest(self):
        cities = geo.cities_within_radius("Curitiba", 20)
        assert cities[0] == "Curitiba"  # ordenado por distância

    def test_larger_radius_is_superset(self):
        small = set(geo.cities_within_radius("Campinas", 15))
        large = set(geo.cities_within_radius("Campinas", 40))
        assert small <= large
        assert len(large) > len(small)

    def test_unknown_city_returns_none(self):
        assert geo.cities_within_radius("Atlantis", 20) is None


class TestHaversine:
    def test_zero_distance(self):
        assert geo.haversine_km(-25.43, -49.27, -25.43, -49.27) == 0

    def test_known_distance_sp_rio(self):
        # São Paulo ↔ Rio de Janeiro: ~360 km em linha reta
        d = geo.haversine_km(-23.5505, -46.6333, -22.9068, -43.1729)
        assert 340 <= d <= 380
