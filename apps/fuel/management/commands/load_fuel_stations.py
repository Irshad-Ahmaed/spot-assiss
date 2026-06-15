import os
import requests
import pandas as pd
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.conf import settings
from apps.fuel.models import FuelStation

class Command(BaseCommand):
    help = 'Load, clean, geocode and bulk-save fuel stations from CSV'

    def handle(self, *args, **options):
        self.stdout.write("Starting fuel stations import pipeline...")

        # Paths
        base_dir = settings.BASE_DIR
        fuel_csv_path = os.path.join(base_dir, 'fuel-prices-for-be-assessment.csv')
        data_dir = os.path.join(base_dir, 'data')
        os.makedirs(data_dir, exist_ok=True)
        cities_csv_path = os.path.join(data_dir, 'us_cities.csv')

        # 1. Download US Cities database if not present
        if not os.path.exists(cities_csv_path):
            self.stdout.write("Downloading US Cities database...")
            url = "https://raw.githubusercontent.com/kelvins/US-Cities-Database/main/csv/us_cities.csv"
            try:
                response = requests.get(url, timeout=15)
                response.raise_for_status()
                with open(cities_csv_path, 'wb') as f:
                    f.write(response.content)
                self.stdout.write("Downloaded and cached US Cities database.")
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"Failed to download cities database: {e}"))
                return
        else:
            self.stdout.write("Using cached US Cities database.")

        # Load US Cities
        try:
            cities_df = pd.read_csv(cities_csv_path)
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Failed to parse cities CSV: {e}"))
            return

        # Prepare lookup dictionary: key='city_state', value=(lat, lon)
        cities_df['city_clean'] = cities_df['CITY'].astype(str).str.strip().str.lower()
        cities_df['state_clean'] = cities_df['STATE_CODE'].astype(str).str.strip().str.lower()
        
        # Build coordinate lookup
        coord_lookup = {}
        for _, row in cities_df.iterrows():
            key = f"{row['city_clean']}_{row['state_clean']}"
            coord_lookup[key] = (float(row['LATITUDE']), float(row['LONGITUDE']))

        # 2. Load Fuel prices CSV
        if not os.path.exists(fuel_csv_path):
            self.stdout.write(self.style.ERROR(f"Fuel CSV not found at {fuel_csv_path}"))
            return

        try:
            fuel_df = pd.read_csv(fuel_csv_path)
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Failed to parse fuel prices CSV: {e}"))
            return

        # Clean column names (strip spaces)
        fuel_df.columns = [c.strip() for c in fuel_df.columns]

        # 3. Clean and filter
        # Filter out Canadian provinces
        canadian_provinces = {'AB', 'BC', 'MB', 'NB', 'NS', 'ON', 'QC', 'SK', 'YT'}
        fuel_df['State'] = fuel_df['State'].astype(str).str.strip()
        fuel_df = fuel_df[~fuel_df['State'].isin(canadian_provinces)]

        # Convert price to numeric for sorting and clean out nulls
        fuel_df['Retail Price'] = pd.to_numeric(fuel_df['Retail Price'], errors='coerce')
        fuel_df = fuel_df.dropna(subset=['Retail Price', 'OPIS Truckstop ID'])
        
        # Deduplicate: sort by price ascending, and drop duplicates keeping first (cheapest)
        fuel_df = fuel_df.sort_values(by='Retail Price', ascending=True)
        fuel_df = fuel_df.drop_duplicates(subset=['OPIS Truckstop ID'], keep='first')

        self.stdout.write(f"Processed {len(fuel_df)} unique US fuel stations.")

        # 4. Map coordinates and prepare objects
        fuel_stations_to_create = []
        skipped_count = 0

        for _, row in fuel_df.iterrows():
            opis_id = int(row['OPIS Truckstop ID'])
            name = str(row['Truckstop Name']).strip()
            address = str(row['Address']).strip()
            city = str(row['City']).strip()
            state = str(row['State']).strip()
            price = Decimal(str(row['Retail Price'])).quantize(Decimal('0.001'))

            # Geocode lookup
            lookup_key = f"{city.lower()}_{state.lower()}"
            coords = coord_lookup.get(lookup_key)

            if coords:
                lat, lon = coords
                fuel_stations_to_create.append(
                    FuelStation(
                        opis_id=opis_id,
                        name=name,
                        address=address,
                        city=city,
                        state=state,
                        latitude=lat,
                        longitude=lon,
                        price=price
                    )
                )
            else:
                skipped_count += 1

        self.stdout.write(f"Matched coordinates for {len(fuel_stations_to_create)} stations. Skipped {skipped_count} unmatched cities.")

        # 5. Bulk Save to database
        self.stdout.write("Clearing existing database records...")
        FuelStation.objects.all().delete()

        self.stdout.write("Inserting new records in bulk...")
        try:
            FuelStation.objects.bulk_create(fuel_stations_to_create)
            self.stdout.write(self.style.SUCCESS("Import completed successfully!"))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Failed to bulk-insert: {e}"))
