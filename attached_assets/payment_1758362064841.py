import requests
import json

class HdevPayment:
    api_id = None
    api_key = None

    @classmethod
    def set_api_key(cls, value=''):
        cls.api_key = value

    @classmethod
    def set_api_id(cls, value=''):
        cls.api_id = value

    @classmethod
    def pay(cls, tel, amount, transaction_ref, link=''):
        url = f'https://payment.hdevtech.cloud/api_pay/api/{cls.api_id}/{cls.api_key}'
        data = {
            'ref': 'pay',
            'tel': tel,
            'tx_ref': transaction_ref,
            'amount': amount,
            'link': link
        }
        try:
            response = requests.post(url, data=data)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Payment error: {e}")
            return None

    @classmethod
    def get_pay(cls, transaction_ref=''):
        url = f'https://payment.hdevtech.cloud/api_pay/api/{cls.api_id}/{cls.api_key}'
        data = {
            'ref': 'read',
            'tx_ref': transaction_ref
        }
        try:
            response = requests.post(url, data=data)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Error getting payment info: {e}")
            return None
