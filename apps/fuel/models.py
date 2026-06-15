from django.db import models


class FuelStation(models.Model):
    opis_id = models.IntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2, db_index=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    price = models.DecimalField(max_digits=6, decimal_places=3, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=['state', 'price']),
        ]

    def __str__(self):
        return f"{self.name} - {self.city}, {self.state} (${self.price})"
