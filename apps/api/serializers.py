from rest_framework import serializers

class RouteRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(
        required=True, 
        min_length=2, 
        error_messages={
            'required': 'origin is required',
            'blank': 'origin is required'
        }
    )
    destination = serializers.CharField(
        required=True, 
        min_length=2, 
        error_messages={
            'required': 'destination is required',
            'blank': 'destination is required'
        }
    )
