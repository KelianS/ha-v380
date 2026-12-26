# The camera encrypts as Home Assistant does: with the same library, at the same version.
FROM python:3.14-alpine
RUN pip install --no-cache-dir --root-user-action ignore cryptography==50.0.2
COPY v380.py /
CMD ["python", "-u", "/v380.py"]
